"""Read-only analysis of saved plans, actual visits and current favorites."""
from collections import Counter
from datetime import date, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from common.enums import SegmentStatus
from destinations.catalog import CATEGORIES, catalog_queryset, counts_by_category
from transport.segments import active_itineraries, effective_status, trip_segments
from transport.trip_routes import subtotal
from trips.models import Itinerary

from .models import VisitRecord
from .views import Period, PrivateView


def date_range(params):
    if any(key not in Period().fields or len(params.getlist(key)) != 1 for key in params):
        raise serializers.ValidationError("시작일과 종료일만 한 번씩 지정해 주세요.")
    query = Period(data=params)
    query.is_valid(raise_exception=True)
    start = query.validated_data.get("start_date", date.min)
    end = query.validated_data.get("end_date", date.max)
    if start > end:
        raise serializers.ValidationError({"end_date": "종료일은 시작일보다 빠를 수 없습니다."})
    return start, end


def visits_in_range(records, start, end):
    # Visit dates refer to the recorded local day, even across the date line.
    unbounded = start == date.min and end == date.max
    for row in records.order_by().iterator():
        if row.visited_at is None:
            # A visit without a time has no known day, so it only counts when no date filter is applied.
            if unbounded:
                yield row
            continue
        day = row.visited_at.astimezone(ZoneInfo(row.timezone)).date()
        if start <= day <= end:
            yield row


def planned_metrics(trip, start, end, filtered):
    def included(day):
        if not filtered:
            return True
        return trip.start_date is not None and start <= trip.start_date + timedelta(days=day - 1) <= end

    items = list(active_itineraries(trip).only("kind", "day_index", "end_day_index", "start_at", "end_at"))
    stops = [item for item in items if included(item.day_index)
             and item.kind in (Itinerary.Kind.VISIT, Itinerary.Kind.ACTIVITY)]
    stay = subtotal((int((item.end_at - item.start_at).total_seconds())
                     for item in stops if item.start_at and item.end_at), len(stops))

    # As in route-summary, scope connections by departure day, after forming adjacency.
    pairs = {(a.pk, b.pk) for a, b in pairwise(items) if included(a.end_day_index)}
    now = timezone.now()
    segments = trip_segments(trip).only("from_itinerary", "to_itinerary", "status", "expires_at",
                                        "distance_m", "duration_sec")
    selected = [s for s in segments if (s.from_itinerary_id, s.to_itinerary_id) in pairs]
    fresh = [s for s in selected if effective_status(s, now) != SegmentStatus.STALE]
    travel = subtotal((s.duration_sec for s in fresh), len(pairs))
    share = None
    if stops and pairs and not stay["unknown_count"] and not travel["unknown_count"]:
        total = stay["subtotal"] + travel["subtotal"]
        if total:
            share = round(100 * travel["subtotal"] / total, 1)
    return {
        "undated_excluded": bool(filtered and not trip.start_date and items),
        "visit_count": sum(item.kind == Itinerary.Kind.VISIT for item in stops),
        "activity_count": sum(item.kind == Itinerary.Kind.ACTIVITY for item in stops),
        "segment_count": len(pairs), "missing_count": len(pairs) - len(selected),
        "stale_count": len(selected) - len(fresh),
        "distance_m": subtotal((s.distance_m for s in fresh), len(pairs)),
        "duration_sec": travel, "stay_sec": stay, "movement_percent": share,
    }


class TripAnalysis(PrivateView):
    @transaction.atomic
    def get(self, request, tid):
        trip = self.get_trip()
        start, end = date_range(request.query_params)
        records = VisitRecord.objects.filter(trip=trip).only(
            "visited_at", "timezone", "destination", "city", "place_label")
        places = set()
        count = 0
        for row in visits_in_range(records, start, end):
            count += 1
            places.add(row.destination_id or (row.city_id, row.place_label.strip().casefold()))
        return Response({
            "title": trip.title,
            "planned": planned_metrics(trip, start, end, bool(request.query_params)),
            "actual": {"visit_count": count, "place_count": len(places),
                       "distance_m": None, "duration_sec": None, "movement_percent": None},
        })


@method_decorator(never_cache, name="dispatch")
class TravelAnalysis(APIView):
    def get(self, request):
        start, end = date_range(request.query_params)
        records = VisitRecord.objects.filter(trip__user=request.user, destination_id__isnull=False)
        if request.query_params:
            ids = {row.destination_id for row in visits_in_range(
                records.only("destination", "visited_at", "timezone"), start, end)}
        else:
            ids = records.order_by().values("destination_id")
        visited = counts_by_category(catalog_queryset().filter(pk__in=ids))
        filters = {"favorites__user": request.user}
        if "start_date" in request.query_params:
            filters["favorites__created_at__date__gte"] = start
        if "end_date" in request.query_params:
            filters["favorites__created_at__date__lte"] = end
        favorites = counts_by_category(catalog_queryset().filter(**filters))
        totals = Counter(visited) + Counter(favorites)
        rows = [{"category": code, "label": CATEGORIES[code], "visited_count": visited.get(code, 0),
                 "favorite_count": favorites.get(code, 0), "total": count}
                for code, count in totals.most_common()]
        return Response({
            "visited_count": sum(visited.values()), "favorite_count": sum(favorites.values()),
            "categories": rows,
            "top_categories": [r["label"] for r in rows if r["total"] == rows[0]["total"]],
        })
