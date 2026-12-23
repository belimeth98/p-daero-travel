"""Place the exact chat candidates in the calendar without another model selection.

The proposed clock times are editable planning defaults, not opening-hour or
route-time claims. Existing entries are left untouched. No external requests.
"""
from collections import Counter
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from trips.scheduling import day_date
from destinations.catalog import catalog_queryset
from trips.flight_windows import country_stays, intersect_stays
from trips.airport_buffers import buffer_values

from .schedule_hints import DEFAULT_VISIT_MINUTES, EARLY_END_TIME
from .place_matching import key
from .place_variety import place_kind


MEALS = {'BREAKFAST': (8 * 60, 10 * 60), 'LUNCH': (11 * 60 + 30, 14 * 60),
         'DINNER': (17 * 60 + 30, 20 * 60)}


def arrange_chat_places(trip, constraints, items, context, place_refs, manual_refs, validate, *, recommendation_types=None, allow_similar=False):
    """Return actual ADD changes, including every required candidate that fits.

    When no safe timed slot fits, a future-day untimed calendar entry is used;
    overlap, pace, protected entries, past days and required-place checks remain
    the responsibility of the same validator used at approval.
    """
    cities = {visit.city_id: visit.city for visit in trip.cities.select_related('city')}
    city_by_slot = {slot: city_id for slot, city_id in enumerate(
        dict.fromkeys(trip.cities.values_list('city_id', flat=True)), 1)}
    active = [item for item in items if item.status != 'CANCELLED']
    loads = Counter(item.day_index for item in active)
    additions = Counter()
    orders = {day: max((item.sort_order for item in active if item.day_index == day), default=0)
              for day in range(1, trip.duration_days + 1)}
    busy = [(item.start_at, item.end_at) for item in active if item.start_at and item.end_at]
    previous_end = {}
    changes = []
    cutoff = max(constraints.not_before, timezone.now()) if constraints.not_before else timezone.now()
    maximum = {'RELAXED': 3, 'BALANCED': 5, 'ACTIVE': 8}[constraints.pace]
    missing_only = {'REQUIRED_DESTINATION_MISSING', 'REQUIRED_MANUAL_PLACE_MISSING'}
    recommendation_types = recommendation_types or {}
    catalog_kinds = {place.pk: place_kind(place.name, place.category_code)
                     for place in catalog_queryset().filter(pk__in=place_refs.values())}
    def identity_for(ref):
        return ('D', place_refs[ref]) if ref in place_refs else ('M', key(manual_refs[ref]['name']))
    day_kinds = Counter((item.day_index, place_kind(item.title,
                         item.destination.category_code if item.destination_id else '')) for item in active)

    for place in sorted(context['places'], key=lambda place: identity_for(place['ref']) in recommendation_types):
        ref = place['ref']
        if ref not in place_refs and ref not in manual_refs:
            continue
        if ref in place_refs and any(item.destination_id == place_refs[ref] for item in active):
            continue
        if ref in manual_refs:
            manual = manual_refs[ref]
            if any(item.city_id == manual['city_id'] and item.title == manual['name'] and
                   (not manual.get('google_place_id') or item.google_place_id == manual['google_place_id']) for item in active):
                continue
        city_id = city_by_slot[place['city_slot']]
        zone = ZoneInfo(cities[city_id].timezone)
        stays = country_stays(active, cities[city_id].country_id, **buffer_values(constraints))
        duration = int(place.get('visit_minutes') or DEFAULT_VISIT_MINUTES)
        preferred = place.get('preferred_day')
        days = ([preferred] if preferred else sorted(range(constraints.from_day_index, trip.duration_days + 1),
                key=lambda day: (loads[day] + additions[day], day)))
        days = [day for day in days if constraints.from_day_index <= day <= trip.duration_days]
        identity = ({'destination_id': place_refs[ref]} if ref in place_refs else {'manual_place': manual_refs[ref]})
        optional = identity_for(ref) in recommendation_types
        kind = recommendation_types.get(identity_for(ref), '')
        if not optional:
            kind = place_kind(manual_refs[ref]['name']) if ref in manual_refs else catalog_kinds.get(place_refs[ref], '')
        chosen = None
        for timed in (True, False):
            for day in days:
                if additions[day] >= maximum:
                    continue
                if optional and not allow_similar and kind and day_kinds[day, kind]:
                    continue
                date = day_date(trip, day)
                if date is None:
                    continue
                candidate = {'action': 'ADD', **identity, 'day_index': day, 'sort_order': orders[day] + 1,
                             'start': None, 'end': None}
                start_at = end_at = None
                if timed:
                    meal = place.get('meal')
                    windows = [MEALS[meal]] if meal else (
                        [MEALS['LUNCH'], MEALS['DINNER']] if place.get('category') == 'FOOD' else [(9 * 60, 18 * 60)])
                    for opening, closing in windows:
                        if day in constraints.early_end_days:
                            closing = min(closing, EARLY_END_TIME.hour * 60 + EARLY_END_TIME.minute)
                        starts = datetime.combine(date, time.min, zone) + timedelta(minutes=opening)
                        ends = datetime.combine(date, time.min, zone) + timedelta(minutes=closing)
                        for left, right in intersect_stays(stays, starts, ends):
                            lower = max([cutoff, left, previous_end.get(day, left)] +
                                [item.end_at + timedelta(minutes=30) for item in active
                                 if item.day_index == day and item.end_at and (item.kind != 'FLIGHT'
                                     or (hasattr(item, 'flight') and item.flight.arrival_city.country_id == cities[city_id].country_id))])
                            starts = lower.astimezone(zone)
                            minutes = starts.hour * 60 + starts.minute + bool(starts.second or starts.microsecond)
                            starts = datetime.combine(starts.date(), time.min, zone) + timedelta(minutes=((minutes + 14) // 15) * 15)
                            while starts + timedelta(minutes=duration) <= right:
                                finish = starts + timedelta(minutes=duration)
                                overlap = next(((left, right) for left, right in busy if starts < right and finish > left), None)
                                if overlap:
                                    starts = (overlap[1] + timedelta(minutes=30)).astimezone(zone)
                                    continue
                                start_at, end_at = starts, finish
                                break
                            if start_at:
                                break
                        if start_at:
                            break
                    if start_at is None:
                        continue
                    candidate.update(start=start_at.strftime('%H:%M'), end=end_at.strftime('%H:%M'))
                elif date <= cutoff.astimezone(zone).date():
                    continue
                checked = validate(trip, constraints, [*changes, candidate])
                if set(checked.issues) - missing_only:
                    continue
                chosen = (candidate, day, start_at, end_at)
                break
            if chosen:
                break
        if chosen:
            candidate, day, start_at, end_at = chosen
            changes.append(candidate)
            additions[day] += 1
            day_kinds[day, kind] += 1
            orders[day] += 1
            if start_at:
                busy.append((start_at, end_at))
                previous_end[day] = end_at + timedelta(minutes=30)
    return changes
