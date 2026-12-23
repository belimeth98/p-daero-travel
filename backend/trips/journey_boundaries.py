"""Untimed departure/return preparation entries; never fabricated flight bookings."""
from zoneinfo import ZoneInfo

from django.utils import timezone

from .models import Itinerary
from .scheduling import day_date


NOTES = {
    'OUTBOUND': '출국 준비 일정 · 항공편·공항·시각 미정. 실제 항공편을 정한 뒤 직접 수정해 주세요.',
    'INBOUND': '입국 준비 일정 · 항공편·공항·시각 미정. 실제 항공편을 정한 뒤 직접 수정해 주세요.',
}


def journey_boundary(item):
    if item.kind != Itinerary.Kind.MOVE:
        return None
    return next((kind for kind, note in NOTES.items() if item.private_note == note), None)


def home_country(trip):
    return trip.departure_city.country_id if trip.departure_city_id else 'KR'


def flight_boundary(item, home):
    """Which journey edge a saved flight covers: leaving home, returning home, or neither."""
    start, end = item.city.country_id, item.flight.arrival_city.country_id
    if start == home and end != home:
        return 'OUTBOUND'
    if start != home and end == home:
        return 'INBOUND'
    return None


def replace_boundaries(trip, item):
    """A real flight takes the place of the untimed entry. Entries with records or a set time stay."""
    if item.status == Itinerary.Status.CANCELLED:
        return
    kind = flight_boundary(item, home_country(trip))
    if kind:
        trip.itineraries.filter(kind=Itinerary.Kind.MOVE, private_note=NOTES[kind], status=Itinerary.Status.PLANNED,
                                start_at__isnull=True, visitrecord__isnull=True, expense__isnull=True).delete()


def missing_boundaries(trip):
    home = home_country(trip)
    visits = list(trip.cities.select_related('city').order_by('visit_order'))
    overseas = [visit for visit in visits if visit.city.country_id != home]
    if not overseas:
        return []
    present = set()
    for item in trip.itineraries.exclude(status='CANCELLED').select_related('city', 'flight__arrival_city'):
        boundary = journey_boundary(item)
        if boundary:
            present.add(boundary)
        if item.kind == Itinerary.Kind.MOVE:
            if item.title.startswith('출국'):
                present.add('OUTBOUND')
            if item.title.startswith('입국'):
                present.add('INBOUND')
        if item.kind == Itinerary.Kind.FLIGHT and hasattr(item, 'flight'):
            if edge := flight_boundary(item, home):
                present.add(edge)
    specs = [('OUTBOUND', 1, overseas[0]), ('INBOUND', trip.duration_days, overseas[-1])]
    return [(kind, day, visit) for kind, day, visit in specs if kind not in present
            and day_date(trip, day) is not None
            and day_date(trip, day) >= timezone.localdate(timezone=ZoneInfo(visit.city.timezone))]


def ensure_journey_boundaries(trip):
    """Called under the approval transaction; return original shifted rows and final changed IDs."""
    before, changed = [], set()
    for kind, day, visit in missing_boundaries(trip):
        rows = list(trip.itineraries.filter(day_index=day).order_by('-sort_order'))
        if kind == 'OUTBOUND':
            # Descending updates preserve the unique (trip, day, order) constraint.
            before.extend(rows)
            for item in rows:
                Itinerary.objects.filter(pk=item.pk).update(sort_order=item.sort_order + 1, updated_at=timezone.now())
                changed.add(item.pk)
            order = 1
        else:
            order = max((item.sort_order for item in rows), default=0) + 1
        item = trip.itineraries.create(city=visit.city, trip_city=visit, title='출국' if kind == 'OUTBOUND' else '입국',
            kind=Itinerary.Kind.MOVE, day_index=day, end_day_index=day, sort_order=order,
            start_timezone=visit.city.timezone, end_timezone=visit.city.timezone, private_note=NOTES[kind])
        changed.add(item.pk)
    # A later draft can append visits beyond a previously inserted return entry.
    for item in trip.itineraries.filter(kind=Itinerary.Kind.MOVE, private_note=NOTES['INBOUND'], status='PLANNED'):
        others = trip.itineraries.filter(day_index=item.day_index).exclude(pk=item.pk)
        last = max(others.values_list('sort_order', flat=True), default=0)
        if item.sort_order <= last:
            before.append(item)
            Itinerary.objects.filter(pk=item.pk).update(sort_order=last + 1, updated_at=timezone.now())
            changed.add(item.pk)
    return before, changed
