from datetime import UTC
from decimal import Decimal, ROUND_HALF_UP, localcontext
from zoneinfo import ZoneInfo

from django.db import connection
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers

from destinations.catalog import catalog_queryset
from destinations.models import Currency, Destination
from trips.models import Itinerary
from trips.serializers import enabled_cities
from .models import Expense, VisitRecord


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


class ExpenseSerializer(RecordSerializer):
    expected_plan_version = serializers.IntegerField(required=False, write_only=True, min_value=1)
    currency_code = serializers.PrimaryKeyRelatedField(source="currency", queryset=Currency.objects.filter(is_active=True))
    base_currency_code = serializers.CharField(source="base_currency_id", read_only=True)
    manual_rate = serializers.DecimalField(max_digits=28, decimal_places=12, required=False,
                                           allow_null=True, write_only=True, min_value=Decimal("0.000000000001"))

    class Meta:
        model = Expense
        fields = ("id", "expected_plan_version", "label", "category", "spent_on", "amount", "currency_code", "base_currency_code",
                  "manual_rate", "exchange_rate", "rate_date", "rate_source", "converted_amount",
                  "itinerary_id", "note", "created_at", "updated_at")
        read_only_fields = ("exchange_rate", "rate_date", "rate_source", "converted_amount")

    def validate(self, attrs):
        attrs.pop("expected_plan_version", None)
        if not attrs:
            raise serializers.ValidationError("저장할 지출 항목을 확인해 주세요.")
        base = self.context["trip"].base_currency
        currency, amount = self.value(attrs, "currency"), self.value(attrs, "amount")
        if amount != amount.quantize(Decimal(1).scaleb(-currency.minor_units)):
            raise serializers.ValidationError({"amount": f"{currency.pk} 소수 자릿수는 최대 {currency.minor_units}자리입니다."})
        previous_rate = self.instance.exchange_rate if self.instance and self.instance.currency_id == currency.pk else None
        rate = attrs.pop("manual_rate", previous_rate)
        if base.pk == currency.pk:
            if rate not in (None, Decimal(1)):
                raise serializers.ValidationError({"manual_rate": "같은 통화의 환율은 1입니다."})
            rate, source = Decimal(1), "SAME_CURRENCY"
        else:
            source = "MANUAL" if rate else None
        converted = None
        if rate is not None:
            with localcontext() as ctx:
                ctx.prec = 50
                converted = (amount * rate).quantize(Decimal(1).scaleb(-base.minor_units), rounding=ROUND_HALF_UP)
            if converted >= Decimal("1e18"):
                raise serializers.ValidationError({"amount": "환산 금액의 저장 범위를 초과했어요."})
        # SQLite returns at most 15 significant digits through Django's DecimalField converter.
        if connection.vendor == "sqlite":
            for field, value in (("amount", amount), ("manual_rate", rate), ("amount", converted)):
                if value is not None and len(value.normalize().as_tuple().digits) > 15:
                    raise serializers.ValidationError({field: "금액 또는 환율의 유효 자릿수를 15자리 이하로 줄여 주세요."})
        attrs.update(base_currency=base, exchange_rate=rate, converted_amount=converted,
                     rate_date=self.value(attrs, "spent_on") if rate else None, rate_source=source)
        return attrs
