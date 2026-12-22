import json
from decimal import Decimal
from itertools import pairwise

from django.core import signing
from django.db import transaction
from django.http import Http404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework import serializers
from rest_framework.response import Response

from common.dto import CoordinateDTO, LocationDTO
from common.enums import AmountStatus, CostBasis, SegmentStatus, TimeType
from destinations.catalog import catalog_queryset
from destinations.models import Currency
from integrations.policies import DataUse
from trips.itineraries import DayFilterSerializer
from trips.models import Itinerary, Trip
from trips.versioning import MAX_VERSION, OwnedTripView, PlanConflict, change_plan, expected_version

from .distance import itinerary_point
from .models import RouteSegment
from .search import group_amount, route_cost, search_routes
from .segments import active_itineraries, active_pairs, effective_status, trip_segments, update_recalculation_flag
from .views import check_upstream, route_query


TOKEN_SALT = "transport.trip-route.selection.v1"
TOKEN_AGE_SECONDS = 300


class OptionChanged(PlanConflict):
    api_error = ("OPTION_CHANGED", "교통편이 변경됐거나 선택 시간이 지났어요. 다시 조회해 주세요.")


class PairSerializer(serializers.Serializer):
    from_itinerary_id = serializers.IntegerField(min_value=1, max_value=MAX_VERSION)
    to_itinerary_id = serializers.IntegerField(min_value=1, max_value=MAX_VERSION)
    query = serializers.DictField(required=False)


class SelectionSerializer(PairSerializer):
    option_id = serializers.CharField(max_length=512)


class SegmentSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=18, decimal_places=4, allow_null=True, read_only=True)
    currency_code = serializers.CharField(source="currency_id", allow_null=True, read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = RouteSegment
        fields = [
            "id", "from_itinerary_id", "to_itinerary_id", "provider", "mode", "transport_service_type",
            "time_type", "schedule_snapshot", "cost_components", "fuel_estimate_inputs", "external_ref",
            "distance_m", "duration_sec", "transfer_count", "amount", "currency_code", "cost_status",
            "cost_basis", "party_size_snapshot", "includes_waiting", "fetched_at", "expires_at", "status",
        ]

    def get_status(self, segment):
        return effective_status(segment, self.context.get("now") or timezone.now())


def itinerary_pair(trip, data):
    ids = data["from_itinerary_id"], data["to_itinerary_id"]
    if ids[0] == ids[1]:
        raise serializers.ValidationError({"to_itinerary_id": "서로 다른 일정을 선택해 주세요."})
    items = trip.itineraries.filter(pk__in=ids).select_related("city", "flight__arrival_city").in_bulk()
    if len(items) != 2:
        raise Http404
    start, end = (items[pk] for pk in ids)
    if ids not in pairwise(active_itineraries(trip).values_list("pk", flat=True)):
        raise serializers.ValidationError({"to_itinerary_id": "여행 순서에서 서로 인접한 활성 일정을 선택해 주세요."})
    return start, end


def endpoint_city(item, *, arriving):
    if arriving and item.kind == Itinerary.Kind.FLIGHT:
        return item.flight.arrival_city
    return item.city


def default_location(item, *, arriving):
    city = endpoint_city(item, arriving=arriving)
    place = None
    if item.destination_id:
        place = catalog_queryset().filter(pk=item.destination_id, city=city).first()
    coordinates = place
    point = None
    if coordinates is not None and coordinates.latitude is not None and coordinates.longitude is not None:
        point = CoordinateDTO(latitude=coordinates.latitude, longitude=coordinates.longitude)
    elif found := itinerary_point(item):
        point = CoordinateDTO(latitude=found[0], longitude=found[1])
    return LocationDTO(name=item.title, location_type="PLACE", country_code=city.country_id,
                       city_name=city.name_ko, timezone=city.timezone, coordinate=point).model_dump(mode="json")


def trip_query(trip, start, end, overrides):
    earliest = start.end_at
    deadline = end.start_at if end.is_fixed or end.kind == Itinerary.Kind.FLIGHT else None
    data = {
        "party_size": trip.party_size, "base_currency_code": trip.base_currency_id,
        "allowed_modes": trip.allowed_modes, "budget": trip.budget, "budget_is_hard_limit": trip.budget_is_hard_limit,
        "efficiency_km_per_l": trip.fuel_efficiency_km_per_l, "fuel_type": trip.fuel_type,
        "departure_at": earliest, "arrival_deadline": deadline,
    }
    data.update(overrides)
    # Resolve only the ends the request did not choose itself; a lookup can call the place search.
    for field, item, arriving in (("origin", start, True), ("destination", end, False)):
        if field not in overrides:
            data[field] = default_location(item, arriving=arriving)
    for field, city in (("origin", endpoint_city(start, arriving=True)), ("destination", end.city)):
        if not isinstance(data[field], dict) or data[field].get("country_code") not in (None, city.country_id):
            raise serializers.ValidationError({field: "일정 도시와 같은 국가의 위치를 보내 주세요."})
        data[field] = {**data[field], "country_code": city.country_id, "timezone": city.timezone}
    query = route_query(data)
    if not overrides and any(location.coordinate is None for location in (query.origin, query.destination)):
        raise serializers.ValidationError({"query": "일정에 확인된 장소 좌표가 없어요. 주소로 위치를 검색해 선택해 주세요."})
    if query.party_size != trip.party_size or query.base_currency_code != trip.base_currency_id:
        raise serializers.ValidationError({"query": "인원과 기준 통화는 여행의 값을 사용해 주세요."})
    if trip.allowed_modes and (not query.allowed_modes or set(query.allowed_modes) - set(trip.allowed_modes)):
        raise serializers.ValidationError({"allowed_modes": "여행이 허용하는 교통수단만 선택해 주세요."})
    if trip.budget_is_hard_limit and (not query.budget_is_hard_limit or query.budget > trip.budget):
        raise serializers.ValidationError({"budget": "여행의 필수 예산을 초과할 수 없어요."})
    if earliest is not None and (query.departure_at is None or query.departure_at < earliest):
        raise serializers.ValidationError({"departure_at": "출발 일정이 끝나는 시각 이후를 선택해 주세요."})
    if deadline is not None and (query.arrival_deadline is None or query.arrival_deadline > deadline):
        raise serializers.ValidationError({"arrival_deadline": "도착 일정의 고정 시작 시각까지 도착해야 해요."})
    return query


def fingerprint(data, purpose):
    return salted_hmac(f"{TOKEN_SALT}.{purpose}", json.dumps(data, sort_keys=True, ensure_ascii=False),
                       algorithm="sha256").hexdigest()


def token_context(trip, start, end, query):
    return fingerprint([trip.user_id, trip.pk, trip.plan_version, start.pk, end.pk, query.model_dump(mode="json")],
                       "selection-context")


def candidate_revision(option):
    data = option.model_dump(mode="json", exclude={
        "fetched_at": True, "expires_at": True, "fuel_estimate": {"fuel_price": {"fetched_at"}},
    })
    return fingerprint(data, "option")


def selection_tokens(result, context):
    return {
        id(row): signing.dumps([row.provider_key, context, candidate_revision(row.option)], salt=TOKEN_SALT)
        for row in result.candidates if row.selection_allowed
    }


def select_fresh(option_id, context, query):
    try:
        provider, signed_context, revision = signing.loads(option_id, max_age=TOKEN_AGE_SECONDS, salt=TOKEN_SALT)
    except (signing.BadSignature, ValueError, TypeError):
        raise OptionChanged() from None
    if not all(isinstance(value, str) for value in (provider, signed_context, revision)):
        raise OptionChanged()
    if not constant_time_compare(signed_context, context):
        raise OptionChanged()
    result = search_routes(query, provider_key=provider)
    check_upstream(result)
    for row in result.candidates:
        candidate = row.option
        if (row.selection_allowed and (candidate.expires_at is None or candidate.expires_at > timezone.now())
                and constant_time_compare(candidate_revision(candidate), revision)):
            return row
    raise OptionChanged()


def project_nested(data, policy, prefix):
    projected = {}
    for key, value in data.items():
        path = f"{prefix}.{key}"
        if isinstance(value, dict):
            children = project_nested(value, policy, path)
            if children:
                projected[key] = children
        elif value is not None and policy.allows(path, DataUse.PERSIST):
            projected[key] = value
    return projected


def segment_values(candidate, query):
    option, policy = candidate.option, candidate.policy
    schedule = project_nested(option.schedule.model_dump(mode="json"), policy,
                              "schedule") if option.schedule is not None else {}
    costs = [fields for cost in option.costs
             if (fields := project_nested(cost.model_dump(mode="json"), policy, "costs"))]
    cost = route_cost(option)
    prefix = "total_cost" if option.total_cost is not None else "costs"
    allowed_cost = cost is not None and all(policy.allows(f"{prefix}.{field}", DataUse.PERSIST)
                                           for field in ("amount", "currency_code", "cost_basis", "amount_status"))
    gross_amount = cost.amount if allowed_cost else None
    # The selected supplier can quote a currency absent from the project's region fixture.
    known_currency = gross_amount is not None and Currency.objects.filter(pk=cost.currency_code).exists()
    valid_amount = known_currency and gross_amount < Decimal("1e14") and gross_amount == round(gross_amount, 4)
    if not valid_amount:
        gross_amount = None
    fields = ("external_ref", "distance_m", "duration_sec", "transfer_count", "includes_waiting",
              "fetched_at", "expires_at")
    projected = {name: getattr(option, name) if policy.allows(name, DataUse.PERSIST) else None for name in fields}
    user_fuel = {"efficiency_km_per_l": str(query.efficiency_km_per_l), "fuel_type": query.fuel_type.value}
    if query.manual_fuel_price:
        user_fuel["manual_fuel_price"] = query.manual_fuel_price.model_dump(mode="json", include={
            "provider", "fuel_type", "unit_price", "currency_code",
        })
    return {
        **projected, "mode": option.mode, "transport_service_type": option.transport_service_type,
        "provider": option.provider, "schedule_snapshot": schedule or None, "cost_components": costs or None,
        "time_type": option.time_type if policy.allows("time_type", DataUse.PERSIST) else TimeType.UNKNOWN,
        "fuel_estimate_inputs": user_fuel if option.mode == "CAR" else None, "amount": gross_amount,
        "currency_id": cost.currency_code if valid_amount else None,
        "cost_basis": cost.cost_basis if valid_amount else CostBasis.UNKNOWN,
        "cost_status": cost.amount_status if valid_amount else AmountStatus.UNKNOWN,
        "party_size_snapshot": query.party_size,
        "query_fingerprint": fingerprint(query.model_dump(mode="json", exclude={"origin", "destination"}), "trip-query"),
        "status": SegmentStatus.VALID if schedule and gross_amount is not None and not candidate.reasons
        else SegmentStatus.UNVERIFIED,
    }


class TripRouteView(OwnedTripView):
    serializer_class = PairSerializer

    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        add_never_cache_headers(response)
        return response

    def prepare(self, request):
        trip = self.get_trip()
        version = expected_version(request)
        if trip.plan_version != version:
            raise PlanConflict()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        start, end = itinerary_pair(trip, data)
        query = trip_query(trip, start, end, data.get("query", {}))
        return trip, version, data, start, end, query


class TripRouteSearchView(TripRouteView):
    def post(self, request, tid):
        trip, version, _, start, end, query = self.prepare(request)
        result = search_routes(query)
        check_upstream(result)
        if not Trip.objects.filter(pk=trip.pk, plan_version=version).exists():
            raise PlanConflict()
        data = result.response(selection_tokens(result, token_context(trip, start, end, query)))
        return Response({**data, "plan_version": version, "from_itinerary_id": start.pk, "to_itinerary_id": end.pk})


class TripRouteSelectionView(TripRouteView):
    serializer_class = SelectionSerializer

    def put(self, request, tid):
        trip, version, data, start, end, query = self.prepare(request)
        candidate = select_fresh(data["option_id"], token_context(trip, start, end, query), query)
        with change_plan(trip, version):
            start, end = itinerary_pair(trip, data)
            segment, _ = RouteSegment.objects.update_or_create(
                from_itinerary=start, to_itinerary=end, defaults=segment_values(candidate, query),
            )
            update_recalculation_flag(trip)
        return Response({**SegmentSerializer(segment).data, "plan_version": trip.plan_version})


class TripRouteReadView(TripRouteView):
    serializer_class = SegmentSerializer

    def get_day(self, trip, request):
        filters = DayFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        day = filters.validated_data.get("day_index")
        if day is not None and day > trip.duration_days:
            raise serializers.ValidationError({"day_index": "여행 기간 안의 일차를 선택해 주세요."})
        return day

    def segments(self, trip, day):
        queryset = trip_segments(trip).exclude(from_itinerary__status=Itinerary.Status.CANCELLED).exclude(
            to_itinerary__status=Itinerary.Status.CANCELLED,
        ).order_by("from_itinerary__day_index", "from_itinerary__sort_order", "pk")
        if day is not None:
            queryset = queryset.filter(from_itinerary__end_day_index=day)
        return queryset


class TripRouteListView(TripRouteReadView):
    @transaction.atomic
    def get(self, request, tid):
        trip = self.get_trip()
        day = self.get_day(trip, request)
        segments = self.paginate_queryset(self.segments(trip, day))
        data = self.get_serializer(segments, many=True, context={"now": timezone.now()}).data
        response = self.get_paginated_response(data)
        response.data["plan_version"] = trip.plan_version
        return response


def subtotal(values, segment_count, *, money=False):
    known = [value for value in values if value is not None]
    amount = sum(known) if known else None
    return {
        "subtotal": str(amount) if money and amount is not None else amount,
        "known_count": len(known), "unknown_count": segment_count - len(known),
    }


def segment_group_cost(segment, currency, party_size):
    if segment.party_size_snapshot != party_size or segment.currency_id != currency:
        return None
    return group_amount(segment.amount, segment.cost_basis, party_size)


class TripRouteSummaryView(TripRouteReadView):
    @transaction.atomic
    def get(self, request, tid):
        trip = self.get_trip()
        day = self.get_day(trip, request)
        pairs = active_pairs(trip, day)
        count = len(pairs)
        now = timezone.now()
        # Current itinerary adjacency is the boundary for totals.
        selected = [segment for segment in self.segments(trip, day)
                    if (segment.from_itinerary_id, segment.to_itinerary_id) in pairs]
        fresh = [segment for segment in selected if effective_status(segment, now) != SegmentStatus.STALE]
        return Response({
            "plan_version": trip.plan_version, "day_index": day, "segment_count": count,
            "selected_count": len(selected), "missing_count": count - len(selected),
            "stale_count": len(selected) - len(fresh),
            "distance_m": subtotal((segment.distance_m for segment in fresh), count),
            "duration_sec": subtotal((segment.duration_sec for segment in fresh), count),
            "cost": {
                **subtotal((segment_group_cost(segment, trip.base_currency_id, trip.party_size)
                            for segment in fresh), count, money=True),
                "currency_code": trip.base_currency_id, "cost_basis": CostBasis.GROUP,
            },
        })
