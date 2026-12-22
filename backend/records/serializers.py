from datetime import UTC
from zoneinfo import ZoneInfo

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers

from destinations.catalog import catalog_queryset
from destinations.models import Destination
from trips.models import Itinerary
from trips.serializers import enabled_cities
from .models import VisitRecord


class RecordSerializer(serializers.ModelSerializer):
    itinerary_id = serializers.PrimaryKeyRelatedField(
        source="itinerary", queryset=Itinerary.objects.none(), required=False, allow_null=True)
    note = serializers.CharField(max_length=5000, allow_blank=True, required=False)

    def get_fields(self):
        fields = super().get_fields()
        fields["itinerary_id"].queryset = self.context["trip"].itineraries.all()
        return fields

    def to_internal_value(self, data):
        if isinstance(data, dict):
            allowed = {k for k, field in self.fields.items() if not field.read_only}
            if not data or set(data) - allowed:
                raise serializers.ValidationError({"input": "저장할 항목을 확인해 주세요."})
        return super().to_internal_value(data)

    def value(self, attrs, key):
        return attrs.get(key, getattr(self.instance, key, None))


class VisitSerializer(RecordSerializer):
    city_id = serializers.PrimaryKeyRelatedField(source="city", queryset=enabled_cities())
    city_name = serializers.CharField(source="city.name_ko", read_only=True)
    destination_id = serializers.PrimaryKeyRelatedField(
        source="destination", queryset=Destination.objects.none(), required=False, allow_null=True)
    visited_at = serializers.DateTimeField(default_timezone=UTC, required=False, allow_null=True)

    class Meta:
        model = VisitRecord
        fields = ("id", "city_id", "city_name", "place_label", "visited_at", "timezone",
                  "destination_id", "itinerary_id", "note", "created_at", "updated_at")

    def get_fields(self):
        fields = super().get_fields()
        fields["destination_id"].queryset = catalog_queryset()
        return fields

    def validate(self, attrs):
        city = self.value(attrs, "city")
        destination = self.value(attrs, "destination")
        if destination and destination.city_id != city.pk:
            raise serializers.ValidationError({"destination_id": "관광지와 방문 도시가 다릅니다."})
        if attrs.get("visited_at") is not None:
            # datetime-local is a wall clock reading in the selected city's zone.
            raw = parse_datetime(str(self.initial_data["visited_at"]))
            if raw is None:
                raise serializers.ValidationError({"visited_at": "방문 시각을 확인해 주세요."})
            if timezone.is_naive(raw):
                zone = ZoneInfo(self.value(attrs, "timezone"))
                instants = {raw.replace(tzinfo=zone, fold=fold).astimezone(UTC) for fold in (0, 1)}
                valid = [t for t in instants if t.astimezone(zone).replace(tzinfo=None) == raw]
                if len(valid) != 1:
                    raise serializers.ValidationError({"visited_at": "시간대 전환 시각입니다. UTC 오프셋을 명시해 주세요."})
                attrs["visited_at"] = valid[0]
            if attrs["visited_at"] > timezone.now():
                raise serializers.ValidationError({"visited_at": "미래 시각은 방문 기록으로 남길 수 없어요."})
        return attrs
