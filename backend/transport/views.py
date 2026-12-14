from decimal import Decimal

from pydantic import ValidationError
from rest_framework import serializers
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import APIView
from django.utils.cache import add_never_cache_headers

from common.dto import RouteQueryDTO
from common.enums import ErrorCode

from .search import search_routes


class PrivateRouteView(APIView):
    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        add_never_cache_headers(response)
        return response


def route_query(data):
    try:
        query = RouteQueryDTO.model_validate(data)
    except ValidationError as exc:
        fields = {".".join(map(str, error["loc"])) or "query": "조회 조건을 확인해 주세요."
                  for error in exc.errors(include_input=False, include_context=False)}
        raise serializers.ValidationError(fields) from None
    if query.party_size > 2147483647:
        raise serializers.ValidationError({"party_size": "유효한 인원을 입력해 주세요."})
    if not Decimal("0.001") <= query.efficiency_km_per_l <= Decimal("99999.999"):
        raise serializers.ValidationError({"efficiency_km_per_l": "연비 범위를 확인해 주세요."})
    if query.budget is not None and query.budget >= Decimal("1e14"):
        raise serializers.ValidationError({"budget": "예산 범위를 확인해 주세요."})
    if query.manual_fuel_price and query.manual_fuel_price.unit_price >= Decimal("1e14"):
        raise serializers.ValidationError({"manual_fuel_price": "유가 범위를 확인해 주세요."})
    origin, destination = query.origin, query.destination
    if (origin.coordinate is not None and origin.coordinate == destination.coordinate
            or origin.external_id and origin.provider == destination.provider
            and origin.external_id == destination.external_id):
        raise serializers.ValidationError({"destination": "출발지와 도착지를 서로 다르게 입력해 주세요."})
    return query


def check_upstream(result):
    if not result.all_failed:
        return
    codes = {error["code"] for error in result.provider_errors}
    exc = APIException()
    if codes == {ErrorCode.UPSTREAM_TIMEOUT}:
        exc.status_code = 504
    elif codes <= {ErrorCode.RATE_LIMITED, ErrorCode.AUTH_ERROR}:
        exc.status_code = 503
    elif codes == {ErrorCode.INVALID_REQUEST}:
        raise serializers.ValidationError({"query": "공급원의 조회 조건을 확인해 주세요."})
    else:
        exc.status_code = 502
    raise exc


class TransportSearchView(PrivateRouteView):
    def post(self, request):
        result = search_routes(route_query(request.data))
        check_upstream(result)
        return Response(result.response())
