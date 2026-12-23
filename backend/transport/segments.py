from itertools import pairwise

from django.db.models import Q
from django.utils import timezone

from common.enums import SegmentStatus
from records.models import Expense
from trips.models import Itinerary
from trips.journey_boundaries import NOTES

from .models import RouteSegment


def active_itineraries(trip):
    return trip.itineraries.exclude(status=Itinerary.Status.CANCELLED).exclude(
        kind=Itinerary.Kind.MOVE, private_note__in=NOTES.values()).order_by("day_index", "sort_order", "id")


def active_pairs(trip, day_index=None):
    rows = active_itineraries(trip).values_list("pk", "end_day_index")
    return {(start, end) for (start, day), (end, _) in pairwise(rows) if day_index is None or day == day_index}


def trip_segments(trip):
    return RouteSegment.objects.filter(from_itinerary__trip=trip, to_itinerary__trip=trip)


TRANSIT_MODES = {"RAIL", "BUS", "SUBWAY", "TRAM", "TRANSIT"}


def mode_allowed(mode, allowed):
    """Screens offer public transport as one choice, so any of its codes permits the others."""
    return not allowed or mode in allowed or (mode in TRANSIT_MODES and bool(TRANSIT_MODES.intersection(allowed)))


def effective_status(segment, now):
    if segment.expires_at is not None and segment.expires_at <= now:
        return SegmentStatus.STALE
    return segment.status


def update_recalculation_flag(trip):
    fresh = trip_segments(trip).exclude(status=SegmentStatus.STALE).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()),
    )
    fresh_pairs = set(fresh.values_list("from_itinerary_id", "to_itinerary_id"))
    trip.routes_need_recalculation = not active_pairs(trip).issubset(fresh_pairs)
    trip.save(update_fields=["routes_need_recalculation"])


def invalidate_segments(trip, *, itinerary_id=None, itinerary_ids=(), all_routes=False, keep_fares=False):
    """Remove displaced pairs and mark affected, still adjacent selections stale."""
    adjacent = active_pairs(trip)
    affected = set(itinerary_ids)
    if itinerary_id is not None:
        affected.add(itinerary_id)
    selections = trip_segments(trip)
    removed, stale = [], []
    for pk, start, end in selections.values_list("pk", "from_itinerary_id", "to_itinerary_id"):
        if (start, end) not in adjacent:
            removed.append(pk)
        elif all_routes or start in affected or end in affected:
            stale.append(pk)
    if removed:
        selections.filter(pk__in=removed).delete()
    if stale:
        # The fare has to be typed again, so its expense goes too, unless the money is already spent
        # (keep_fares). Deleted pairs take theirs by cascade.
        if not keep_fares:
            Expense.objects.filter(route_segment_id__in=stale).delete()
        selections.filter(pk__in=stale).exclude(status=SegmentStatus.STALE).update(
            status=SegmentStatus.STALE, updated_at=timezone.now(),
        )
