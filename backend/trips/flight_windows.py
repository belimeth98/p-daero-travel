"""Local country-presence windows inferred from the user's timed flights."""
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .journey_boundaries import journey_boundary
from .models import Itinerary
from .scheduling import day_date
from .airport_buffers import ARRIVAL_BUFFER_MINUTES, DEPARTURE_BUFFER_MINUTES


def country_stays(items, country, *, arrival_buffer_minutes=0, departure_buffer_minutes=0):
    flights = sorted((item for item in items if item.status != 'CANCELLED' and item.kind == 'FLIGHT'
                      and item.start_at is not None and item.end_at is not None and hasattr(item, 'flight')),
                     key=lambda item: item.start_at)
    if not any(country in (item.city.country_id, item.flight.arrival_city.country_id) for item in flights):
        return None
    current, opened = flights[0].city.country_id, None
    windows = []
    for flight in flights:
        if current == country:
            windows.append((opened, flight.start_at - timedelta(minutes=departure_buffer_minutes)))
        current, opened = flight.flight.arrival_city.country_id, flight.end_at + timedelta(minutes=arrival_buffer_minutes)
    if current == country:
        windows.append((opened, None))
    return [(left, right) for left, right in windows if left is None or right is None or left < right]


def intersect_stays(stays, start, end):
    if stays is None:
        return [(start, end)]
    return [(max(start, left) if left else start, min(end, right) if right else end)
            for left, right in stays if (left is None or left < end) and (right is None or right > start)]


def flight_window_issue(items, item, *, arrival_buffer_minutes=ARRIVAL_BUFFER_MINUTES,
                        departure_buffer_minutes=DEPARTURE_BUFFER_MINUTES):
    if item.status == 'CANCELLED' or item.kind not in ('VISIT', 'ACTIVITY'):
        return None
    items = list(items)
    raw_stays = country_stays(items, item.city.country_id)
    stays = country_stays(items, item.city.country_id, arrival_buffer_minutes=arrival_buffer_minutes,
                          departure_buffer_minutes=departure_buffer_minutes)
    if stays is None:
        return None
    if item.start_at is None or item.end_at is None:
        date = day_date(item.trip, item.day_index)
        if date is None:
            return None
        start = datetime.combine(date, time.min, ZoneInfo(item.start_timezone))
        end = start + timedelta(days=1)
        if not intersect_stays(stays, start, end):
            return 'OUTSIDE_FLIGHT_STAY'
        if not any((left is None or start >= left) and (right is None or end <= right) for left, right in stays):
            return 'FLIGHT_TIME_REQUIRED'
        return None
    if not any((left is None or item.start_at >= left) and (right is None or item.end_at <= right)
               for left, right in stays):
        if any((left is None or item.start_at >= left) and (right is None or item.end_at <= right)
               for left, right in raw_stays):
            return 'INSUFFICIENT_AIRPORT_BUFFER'
        return 'OUTSIDE_FLIGHT_STAY'
    return None


def normalize_flight_day_orders(candidate, original):
    """Reindex display positions only; booked flight times/identity/fixed state stay intact."""
    all_items = list(candidate.items.values())
    if len({(item.day_index, item.sort_order) for item in all_items}) != len(all_items):
        return
    touched = {values['day_index'] for _, values in candidate.changes}
    flight_days = {item.day_index for item in all_items if item.kind == 'FLIGHT' and item.status != 'CANCELLED'} & touched
    changes = {(values['day_index'], values['sort_order']): values for _, values in candidate.changes}
    def order(item):
        boundary = journey_boundary(item)
        edge = -1 if boundary == 'OUTBOUND' else 1 if boundary == 'INBOUND' else 0
        return (item.status == 'CANCELLED', edge, item.start_at or datetime.max.replace(tzinfo=UTC), item.sort_order)
    for day in flight_days:
        for position, item in enumerate(sorted((item for item in all_items if item.day_index == day), key=order), 1):
            if item.sort_order == position:
                continue
            values = changes.get((day, item.sort_order))
            if values is not None:
                values['sort_order'] = position
            elif item.pk in original:
                candidate.changes.append((original[item.pk], {'day_index': day, 'sort_order': position}))
            copied = Itinerary(**{field.attname: getattr(item, field.attname) for field in Itinerary._meta.concrete_fields})
            copied.sort_order = position
            candidate.items[item.pk] = copied
