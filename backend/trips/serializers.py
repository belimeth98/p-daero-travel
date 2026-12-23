from datetime import date

from django.db import transaction
from rest_framework import serializers

from accounts.models import TravelProfile
from accounts.serializers import PriorityField
from common.enums import Mode
from destinations.models import City, Currency

from .models import Trip, TripCity


def enabled_cities():
    return City.objects.filter(is_enabled=True, country__is_enabled=True)


class TripCitySerializer(serializers.ModelSerializer):
    city_id = serializers.PrimaryKeyRelatedField(source="city", queryset=enabled_cities())
    name_ko = serializers.CharField(source="city.name_ko", read_only=True)
    country_code = serializers.CharField(source="city.country_id", read_only=True)
    timezone = serializers.CharField(source="city.timezone", read_only=True)

    class Meta:
        model = TripCity
        fields = ["id", "city_id", "visit_order", "name_ko", "country_code", "timezone"]

    def validate_visit_order(self, order):
        existing = self.context["trip"].cities.filter(visit_order=order)
        if self.instance is not None:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise serializers.ValidationError("이미 사용 중인 방문 순서예요.")
        return order

    def validate(self, attrs):
        if self.instance is not None and not attrs:
            raise serializers.ValidationError("수정할 방문 도시 정보를 보내 주세요.")
        return attrs


class TripSerializer(serializers.ModelSerializer):
    departure_city_id = serializers.PrimaryKeyRelatedField(
        source="departure_city", queryset=enabled_cities(), required=False, allow_null=True,
    )
    base_currency_code = serializers.PrimaryKeyRelatedField(source="base_currency", queryset=Currency.objects.all(),
                                                            required=False)
    city_ids = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=2**63 - 1),
                                     allow_empty=False, required=False)
    cities = TripCitySerializer(many=True, read_only=True)
    end_date = serializers.DateField(read_only=True)
    trip_type = serializers.SerializerMethodField()
    departure_city_name = serializers.SerializerMethodField()
    allowed_modes = serializers.ListField(child=serializers.ChoiceField(choices=list(Mode)), required=False)
    priority = PriorityField()

    class Meta:
        model = Trip
        fields = [
            "id", "title", "start_date", "end_date", "duration_days", "party_size", "departure_city_id",
            "departure_city_name",
            "base_currency_code", "budget", "allowed_modes", "priority",
            "fuel_efficiency_km_per_l", "fuel_type", "status", "city_ids", "cities", "trip_type",
            "plan_version", "routes_need_recalculation", "created_at", "updated_at",
        ]
        read_only_fields = ["plan_version", "routes_need_recalculation"]

    def get_departure_city_name(self, trip):
        return trip.departure_city.name_ko if trip.departure_city_id else None

    def get_trip_type(self, trip):
        departure_country = trip.departure_city.country_id if trip.departure_city_id else "KR"
        return ("INTERNATIONAL" if any(visit.city.country_id != departure_country for visit in trip.cities.all())
                else "DOMESTIC")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["city_ids"] = [city.city_id for city in instance.cities.all()]
        return data

    def validate_city_ids(self, ids):
        cities = enabled_cities().in_bulk(ids)
        if set(cities) != set(ids):
            raise serializers.ValidationError("지원하는 방문 도시만 선택해 주세요.")
        return [cities[city_id] for city_id in ids]

    def validate_allowed_modes(self, modes):
        return list(dict.fromkeys(modes))

    def validate(self, attrs):
        current = self.instance
        if (current and "base_currency" in attrs and attrs["base_currency"].pk != current.base_currency_id
                and current.expenses.exists()):
            raise serializers.ValidationError({"base_currency_code": "실제 지출이 있는 여행의 기준 통화는 변경할 수 없어요."})
        if current is None and "city_ids" not in attrs:
            raise serializers.ValidationError({"city_ids": "방문 도시를 한 곳 이상 선택해 주세요."})
        if current is not None and "city_ids" in attrs:
            raise serializers.ValidationError({"city_ids": "방문 도시는 여행의 cities API에서 수정해 주세요."})
        if current is not None and not attrs:
            raise serializers.ValidationError("수정할 여행 정보를 보내 주세요.")
        start = attrs.get("start_date", current.start_date if current else None)
        duration = attrs.get("duration_days", current.duration_days if current else None)
        status = attrs.get("status", current.status if current else Trip.Status.DRAFT)
        if start is None and status != Trip.Status.DRAFT:
            raise serializers.ValidationError({"start_date": "초안 이외의 여행에는 시작일이 필요해요."})
        if start is not None and duration - 1 > (date.max - start).days:
            raise serializers.ValidationError({"duration_days": "표현할 수 있는 여행 종료일을 초과했어요."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        cities = validated_data.pop("city_ids")
        profile = TravelProfile.objects.filter(user=validated_data["user"]).first()
        if profile is not None:
            validated_data.setdefault("fuel_type", profile.fuel_type)
            validated_data.setdefault("fuel_efficiency_km_per_l", profile.fuel_efficiency_km_per_l)
        if "base_currency" not in validated_data:
            # The form no longer asks: keep the member's default, else the first city's currency.
            validated_data["base_currency"] = ((profile and profile.base_currency)
                                               or cities[0].country.default_currency)
        trip = super().create(validated_data)
        TripCity.objects.bulk_create([
            TripCity(trip=trip, city=city, visit_order=order)
            for order, city in enumerate(cities, start=1)
        ])
        return trip
