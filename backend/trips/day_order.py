"""Keep one day's display positions in clock order."""
from django.utils import timezone

from .journey_boundaries import journey_boundary
from .models import Itinerary


def order_day(trip, day):
    """Timed entries follow the clock; untimed and cancelled ones keep their places.

    Only positions change, and the day keeps the same set of numbers. Call inside the
    plan transaction. Returns the moved rows as they were, and their IDs.
    """
    rows = list(trip.itineraries.filter(day_index=day).order_by("sort_order", "pk"))
    slots = [index for index, row in enumerate(rows)
             if row.start_at is not None and row.status != Itinerary.Status.CANCELLED
             and journey_boundary(row) is None]
    ordered = list(rows)
    for index, row in zip(slots, sorted((rows[index] for index in slots), key=lambda row: row.start_at)):
        ordered[index] = row
    moves = [(row, place.sort_order) for place, row in zip(rows, ordered) if row.pk != place.pk]
    if not moves:
        return [], set()
    # Park the moved rows first so the unique (trip, day, order) constraint holds throughout.
    free = rows[-1].sort_order
    for offset, (row, _) in enumerate(moves, 1):
        Itinerary.objects.filter(pk=row.pk).update(sort_order=free + offset)
    now = timezone.now()
    for row, order in moves:
        Itinerary.objects.filter(pk=row.pk).update(sort_order=order, updated_at=now)
    return [row for row, _ in moves], {row.pk for row, _ in moves}
