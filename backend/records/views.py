from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.functional import cached_property
from rest_framework import generics, serializers
from rest_framework.response import Response

from common.enums import SegmentStatus
from transport.segments import active_pairs, effective_status, trip_segments
from transport.trip_routes import segment_group_cost
from trips.models import FlightSchedule, Itinerary
from trips.versioning import OwnedTripView, change_plan, expected_version
from .serializers import ExpenseSerializer, VisitSerializer


class PrivateView(OwnedTripView):
    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        add_never_cache_headers(response)
        return response


class Records(PrivateView):
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    @cached_property
    def trip(self):
        return self.get_trip()

    def get_queryset(self):
        return self.serializer_class.Meta.model.objects.filter(trip=self.trip).select_related("itinerary")

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "trip": self.trip}

    def perform_create(self, serializer):
        serializer.save(trip=self.trip)

    def write(self, action, request, *args, **kwargs):
        if self.serializer_class is ExpenseSerializer:
            supplied = ("If-Match" in request.headers if request.method == "DELETE"
                        else isinstance(request.data, dict) and "expected_plan_version" in request.data)
            version = expected_version(request) if supplied else self.trip.plan_version
            context = change_plan(self.trip, version)
        else:
            context = transaction.atomic()
        with context:
            response = action(request, *args, **kwargs)
            if response.data is not None:
                response.data["plan_version"] = self.trip.plan_version
            return response


class RecordList(Records, generics.ListCreateAPIView):
    def get_queryset(self):
        query = super().get_queryset()
        if self.serializer_class is VisitSerializer:
            return query.select_related("city")
        return expense_period(query, self.request.query_params)[0]

    def post(self, request, *args, **kwargs):
        return self.write(super().post, request, *args, **kwargs)


class RecordDetail(Records, generics.RetrieveUpdateDestroyAPIView):
    def patch(self, request, *args, **kwargs):
        return self.write(super().patch, request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        return self.write(super().delete, request, *args, **kwargs)


class Period(serializers.Serializer):
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)


def expense_period(items, params):
    period = Period(data=params)
    period.is_valid(raise_exception=True)
    dates = period.validated_data
    if start := dates.get("start_date"):
        items = items.filter(spent_on__gte=start)
    if end := dates.get("end_date"):
        if start and start > end:
            raise serializers.ValidationError({"end_date": "종료일이 시작일보다 빠릅니다."})
        items = items.filter(spent_on__lte=end)
    return items, dates


def transport_estimate(trip):
    pairs = active_pairs(trip)
    now = timezone.now()
    values = [segment_group_cost(segment, trip.base_currency_id, trip.party_size)
              for segment in trip_segments(trip)
              if (segment.from_itinerary_id, segment.to_itinerary_id) in pairs
              and effective_status(segment, now) != SegmentStatus.STALE]
    known = [x for x in values if x is not None]
    flights = FlightSchedule.objects.filter(itinerary__trip=trip, itinerary__kind=Itinerary.Kind.FLIGHT).exclude(
        itinerary__status=Itinerary.Status.CANCELLED)
    fares, missing = [], 0
    for price, code in flights.values_list("estimated_amount", "currency_id"):
        if price is None or code != trip.base_currency_id:
            missing += 1
        else:
            fares.append(price)
    return {
        "estimated_total": str(sum(known) + sum(fares)) if known or fares else None,
        "estimated_unknown_count": len(pairs) - len(known) + missing,
        "segment_estimated_total": str(sum(known)) if known else None,
        "flight_estimated_total": str(sum(fares)) if fares else None,
        "flight_unknown_count": missing,
    }


class ExpenseSummary(PrivateView):
    @transaction.atomic
    def get(self, request, tid):
        trip = self.get_trip()
        items, dates = expense_period(trip.expenses.all(), request.query_params)
        total, missing = Decimal("0.0000"), []
        for pk, value, base in items.values_list("id", "converted_amount", "base_currency_id"):
            if value is None or base != trip.base_currency_id:
                missing.append(pk)
            else:
                total += value
        return Response({
            "plan_version": trip.plan_version, "base_currency_code": trip.base_currency_id,
            "budget": str(trip.budget) if trip.budget is not None else None,
            **transport_estimate(trip),
            "estimated_scope": "TRIP_TRANSPORT", "actual_total": str(total),
            "unconverted_items": missing, "is_partial": bool(missing),
            "remaining": str(trip.budget - total) if not missing and trip.budget is not None and not dates else None,
        })
