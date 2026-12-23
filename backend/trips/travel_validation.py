"""Request-only schedule checks. External values never enter AI proposals or snapshots."""
from itertools import pairwise

from django.utils import timezone

from common.dto import CoordinateDTO, LocationDTO, RouteQueryDTO
from common.enums import SegmentStatus
from destinations.catalog import catalog_queryset
from integrations.adapters.domestic.road import ROAD_POLICIES
from integrations.policies import DataUse
from transport.domestic import DomesticTransport, eligible_providers
from transport.segments import effective_status, mode_allowed, trip_segments

from .models import Itinerary
from .flight_windows import flight_window_issue
from .airport_buffers import buffer_values, saved_airport_buffers
from .journey_boundaries import journey_boundary
from .scheduling import validate_schedule


MAX_LOOKUPS = 4


def selected_duration(segment, start, end, original, now, allowed_modes):
    """A saved travel time remains usable only for the same places and a fresh selection."""
    if segment is None or effective_status(segment, now) != SegmentStatus.VALID:
        return None
    if not mode_allowed(segment.mode, allowed_modes):
        return None
    policy = ROAD_POLICIES.get(segment.provider)
    typed = segment.provider == 'MANUAL'
    if not typed and (policy is None or not policy.allows('duration_sec', DataUse.CALCULATE)):
        return None
    # Retiming departure invalidates the selected service. The new schedule needs a fresh
    # choice; the old departure must not make an otherwise valid replan impossible to approve.
    previous_start = original.get(start.pk)
    if previous_start is None or previous_start.end_at != start.end_at:
        return None
    for item in (start, end):
        before = original.get(item.pk)
        if before is None or any(getattr(before, key) != getattr(item, key)
                                 for key in ('city_id', 'destination_id', 'kind', 'trip_city_id')):
            return None
    if segment.time_type != 'ESTIMATED' or segment.duration_sec is None or segment.includes_waiting is not True:
        return None
    return {'duration': segment.duration_sec, 'missed_departure': False, 'provider': segment.provider}


def validate_trip_schedule(trip, items=None, *, focus_ids=None, transport=None, now=None, airport_buffers=None):
    now = now or timezone.now()
    original = {item.pk: item for item in trip.itineraries.select_related('city').all()}
    items = list(original.values()) if items is None else list(items)
    selected = items if focus_ids is None else [item for item in items if item.pk in focus_ids]
    report = validate_schedule(selected)
    airport_buffers = saved_airport_buffers(trip) if airport_buffers is None else buffer_values(airport_buffers)
    report['conflicts'].extend({'code': issue, 'itinerary_ids': [item.pk]}
                               for item in selected if (issue := flight_window_issue(items, item, **airport_buffers)))
    report['warnings'] = [row for row in report['warnings'] if row['code'] != 'TRAVEL_TIME_UNVERIFIED']
    report.update(travel=[], plan_version=trip.plan_version)
    active = sorted((item for item in items if item.status != Itinerary.Status.CANCELLED and not journey_boundary(item)),
                    key=lambda item: (item.day_index, item.sort_order, item.pk))
    segments = {(row.from_itinerary_id, row.to_itinerary_id): row for row in trip_segments(trip)}
    place_ids = {item.destination_id for item in active if item.destination_id}
    places = catalog_queryset().filter(pk__in=place_ids).in_bulk()
    calls = 0

    for start, end in pairwise(active):
        if focus_ids is not None and not ({start.pk, end.pk} & focus_ids):
            continue
        row = {'from_itinerary_id': start.pk, 'to_itinerary_id': end.pk,
               'from_title': start.title, 'to_title': end.title, 'status': 'UNVERIFIED', 'reason': 'TIME_MISSING'}
        report['travel'].append(row)
        if start.end_at is None or end.start_at is None:
            continue
        if end.start_at <= now and start.end_at <= now:
            row.update(status='NOT_REQUIRED', reason='PAST')
            continue
        available = (end.start_at - start.end_at).total_seconds()
        row['available_sec'] = available
        if available < 0:
            row.update(status='INFEASIBLE', reason='ORDER_CONFLICT')
            continue
        if (start.kind != Itinerary.Kind.FLIGHT and start.destination_id
                and start.destination_id == end.destination_id and start.city_id == end.city_id
                and start.destination_id in places):
            row.update(status='FEASIBLE', reason='SAME_PLACE', required_sec=0)
            continue
        segment = segments.get((start.pk, end.pk))
        duration = selected_duration(segment, start, end, original, now, trip.allowed_modes)
        if duration is not None:
            row.update(status='INFEASIBLE' if duration['duration'] > available else 'FEASIBLE',
                       reason='SELECTED_ROUTE', required_sec=max(0, duration['duration']),
                       provider=duration['provider'])
            continue
        # Expired or displaced selections must be selected again; their duration is not evidence.
        if segment is not None:
            row['reason'] = 'ROUTE_RESELECTION_REQUIRED'
            continue
        points = []
        for item in (start, end):
            place = places.get(item.destination_id)
            if (item.kind == Itinerary.Kind.FLIGHT or place is None or place.city_id != item.city_id
                    or place.latitude is None or place.longitude is None):
                break
            points.append(LocationDTO(name=item.title, country_code=item.city.country_id, location_type='PLACE',
                                      coordinate=CoordinateDTO(latitude=place.latitude, longitude=place.longitude)))
        if len(points) != 2:
            row['reason'] = 'LOCATION_UNVERIFIED'
            continue
        transport = transport or DomesticTransport()
        query = RouteQueryDTO(origin=points[0], destination=points[1], allowed_modes=trip.allowed_modes,
                              departure_at=start.end_at, party_size=trip.party_size,
                              base_currency_code=trip.base_currency_id)
        providers = eligible_providers(query, transit_provider=transport.transit_provider)
        durations, errors, incomplete = [], [], False
        permitted = 0
        for provider in providers:
            _, policy = transport.routes.resolve(provider)
            if not policy.allows('duration_sec', DataUse.CALCULATE):
                incomplete = True
                continue
            permitted += 1
            if calls >= MAX_LOOKUPS:
                incomplete = True
                continue
            calls += 1
            result = transport.search(provider, query)
            if not result.ok:
                errors.append(str(result.error.code))
                continue
            if not result.data:
                incomplete = True
            for option in result.data or []:
                if ((option.expires_at is not None and option.expires_at <= now)
                        or option.duration_sec is None or option.verification_status not in {'VERIFIED', 'WALK_ONLY'}
                        or (trip.allowed_modes and option.mode not in trip.allowed_modes)):
                    incomplete = True
                    continue
                if option.mode in {'CAR', 'TAXI', 'WALK'} or option.includes_waiting is True:
                    durations.append(option.duration_sec)
                else:
                    incomplete = True
        if durations and min(durations) <= available:
            row.update(status='FEASIBLE', reason='ROUTE_LOOKUP', required_sec=min(durations))
        elif errors:
            row.update(status='LOOKUP_FAILED', reason='PROVIDER_ERROR', error_codes=sorted(set(errors)))
        elif durations and not incomplete:
            row.update(status='INFEASIBLE', reason='INSUFFICIENT_TIME', required_sec=min(durations))
        else:
            row['reason'] = 'POLICY_RESTRICTED' if not permitted else 'ROUTE_UNVERIFIED'

    for row in report['travel']:
        if row['status'] == 'INFEASIBLE' and not any(
                conflict['code'] == 'TIME_OVERLAP' and set(conflict['itinerary_ids'])
                == {row['from_itinerary_id'], row['to_itinerary_id']} for conflict in report['conflicts']):
            report['conflicts'].append({'code': 'TRAVEL_TIME_INFEASIBLE',
                                        'itinerary_ids': [row['from_itinerary_id'], row['to_itinerary_id']]})
    codes = {'LOOKUP_FAILED': 'TRAVEL_TIME_LOOKUP_FAILED', 'UNVERIFIED': 'TRAVEL_TIME_UNVERIFIED'}
    for code in dict.fromkeys(codes[row['status']] for row in report['travel'] if row['status'] in codes):
        report['warnings'].append({'code': code})
    return report
