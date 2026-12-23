from decimal import Decimal
from datetime import timedelta
from itertools import pairwise

from django.db import transaction
from django.http import Http404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework import serializers
from rest_framework.response import Response

from common.enums import AmountStatus, CostBasis, Mode, SegmentStatus, TimeType
from records.models import Expense
from trips.itineraries import DayFilterSerializer
from trips.models import Itinerary
from trips.versioning import MAX_VERSION, OwnedTripView, PlanConflict, change_plan, expected_version

from .models import RouteSegment
from .segments import active_itineraries, active_pairs, effective_status, mode_allowed, trip_segments, update_recalculation_flag


class PairSerializer(serializers.Serializer):
    from_itinerary_id = serializers.IntegerField(min_value=1, max_value=MAX_VERSION)
    to_itinerary_id = serializers.IntegerField(min_value=1, max_value=MAX_VERSION)


class ManualSegmentSerializer(PairSerializer):
    """What the traveller read on a map and typed in; nothing here comes from a provider response."""

    mode = serializers.ChoiceField(choices=[mode.value for mode in Mode])
    duration_min = serializers.IntegerField(min_value=1, max_value=60 * 24 * 7)
    transfer_count = serializers.IntegerField(min_value=0, max_value=99, required=False, allow_null=True)
    # The whole party's fare in the trip's currency.
    fare = serializers.DecimalField(max_digits=15, decimal_places=4, min_value=Decimal(0), required=False, allow_null=True)
    note = serializers.CharField(max_length=200, required=False, allow_blank=True)


class SegmentSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=18, decimal_places=4, read_only=True, allow_null=True)
    currency_code = serializers.CharField(source="currency_id", read_only=True, allow_null=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = RouteSegment
        fields = [
            "id", "from_itinerary_id", "to_itinerary_id", "provider", "mode", "transport_service_type",
            "time_type", "schedule_snapshot", "external_ref", "distance_m", "duration_sec", "transfer_count", "amount", "currency_code",
            "note", "party_size_snapshot", "includes_waiting", "fetched_at", "expires_at", "status",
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


def manual_values(trip, data):
    """Every column is written so nothing from an earlier selection stays behind."""
    fare = data.get("fare")
    if fare is not None and fare != fare.quantize(Decimal(1).scaleb(-trip.base_currency.minor_units)):
        raise serializers.ValidationError(
            {"fare": f"{trip.base_currency_id} 소수 자릿수는 최대 {trip.base_currency.minor_units}자리입니다."})
    return {
        "mode": data["mode"], "provider": "MANUAL", "duration_sec": data["duration_min"] * 60,
        "transfer_count": data.get("transfer_count"), "note": data.get("note", ""),
        "time_type": TimeType.ESTIMATED, "includes_waiting": True, "status": SegmentStatus.VALID,
        "party_size_snapshot": trip.party_size, "query_fingerprint": "manual",
        "transport_service_type": None, "external_ref": None, "schedule_snapshot": None, "distance_m": None,
        "cost_components": None, "fuel_estimate_inputs": None,
        "amount": fare, "currency": None if fare is None else trip.base_currency,
        "cost_status": AmountStatus.UNKNOWN if fare is None else AmountStatus.PROVIDED,
        "cost_basis": CostBasis.UNKNOWN if fare is None else CostBasis.GROUP,
        "fetched_at": None, "expires_at": None,
    }


def sync_fare_expense(trip, segment, start):
    """Keep one transport expense in step with the typed fare. An undated trip has no day to record it on."""
    if segment.amount is None or trip.start_date is None:
        Expense.objects.filter(route_segment=segment).delete()
        return
    day = trip.start_date + timedelta(days=start.end_day_index - 1)
    Expense.objects.update_or_create(route_segment=segment, defaults={
        "trip": trip, "label": "교통비", "category": Expense.Category.TRANSPORT, "spent_on": day,
        "amount": segment.amount, "currency": trip.base_currency, "base_currency": trip.base_currency,
        "exchange_rate": Decimal(1), "converted_amount": segment.amount, "rate_date": day,
        "rate_source": "SAME_CURRENCY",
    })


class TripRouteView(OwnedTripView):
    serializer_class = PairSerializer

    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        add_never_cache_headers(response)
        return response


class TripRouteSelectionView(TripRouteView):
    serializer_class = ManualSegmentSerializer

    def put(self, request, tid):
        trip = self.get_trip()
        version = expected_version(request)
        if trip.plan_version != version:
            raise PlanConflict()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not mode_allowed(data["mode"], trip.allowed_modes):
            raise serializers.ValidationError({"mode": "여행이 허용하는 교통수단만 선택해 주세요."})
        with change_plan(trip, version):
            start, end = itinerary_pair(trip, data)
            segment, _ = RouteSegment.objects.update_or_create(
                from_itinerary=start, to_itinerary=end, defaults=manual_values(trip, data),
            )
            sync_fare_expense(trip, segment, start)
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


def subtotal(values, segment_count):
    known = [value for value in values if value is not None]
    return {
        "subtotal": sum(known) if known else None,
        "known_count": len(known), "unknown_count": segment_count - len(known),
    }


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
        })
