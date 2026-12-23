from datetime import date

from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from common.dto import ExchangeRateDTO
from destinations.models import Currency
from integrations.adapters.domestic.common import AdapterFailure, JsonClient
from .views import PrivateView


class RateQuery(serializers.Serializer):
    from_currency = serializers.RegexField(r"^[A-Z]{3}$")
    to_currency = serializers.RegexField(r"^[A-Z]{3}$")
    requested_date = serializers.DateField(required=False)

    def validate(self, attrs):
        codes = {attrs["from_currency"], attrs["to_currency"]}
        if Currency.objects.filter(is_active=True, code__in=codes).count() != len(codes):
            raise serializers.ValidationError("지원하는 통화를 선택해 주세요.")
        if attrs.get("requested_date", timezone.localdate()) > timezone.localdate():
            raise serializers.ValidationError("미래 환율은 조회할 수 없어요.")
        return attrs


def reference_rate(from_currency, to_currency, requested_date=None):
    day = requested_date or timezone.localdate()
    provider, value, effective = "SAME_CURRENCY", "1", day
    if from_currency != to_currency:
        provider = "FRANKFURTER"
        row = JsonClient().request(
            f"https://api.frankfurter.dev/v2/rate/{from_currency}/{to_currency}",
            params={"date": day.isoformat()} if requested_date else {},
        )
        effective = date.fromisoformat(row["date"])
        if row["base"] != from_currency or row["quote"] != to_currency or effective > day:
            raise ValueError("Unexpected currency or date")
        value = str(row["rate"])
    return ExchangeRateDTO(provider=provider, from_currency=from_currency, to_currency=to_currency,
                           rate=value, requested_date=requested_date, rate_date=effective,
                           rate_source=provider, fetched_at=timezone.now())


class RateView(PrivateView):
    def get(self, request):
        query = RateQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        try:
            rate = reference_rate(**query.validated_data)
        except (AdapterFailure, KeyError, TypeError, ValueError, OverflowError):
            return Response({"available": False, "rate": None, "can_persist": False,
                             "message": "환율을 확인하지 못했어요. 직접 입력하거나 미환산으로 저장하세요."})
        return Response({**rate.model_dump(mode="json"), "available": True,
                         "can_persist": rate.provider == "SAME_CURRENCY"})
