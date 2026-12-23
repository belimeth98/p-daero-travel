import json
from dataclasses import dataclass, field
from collections import defaultdict, deque
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from pydantic import ValidationError as SchemaError
from rest_framework import serializers
from rest_framework.exceptions import APIException

from community.models import CourseCopy
from destinations.catalog import catalog_queryset
from records.models import Expense, VisitRecord
from trips.place_lookup import kakao_reference
from trips.itineraries import ItinerarySerializer
from trips.models import Itinerary, Trip
from trips.flight_windows import flight_window_issue, normalize_flight_day_orders
from trips.airport_buffers import buffer_values
from trips.scheduling import day_date, validate_schedule
from trips.versioning import PlanConflict

from .chat import request_reply
from .candidate_selection import OTHER, balanced_queue, ranked_candidates
from .models import AIProposal
from .schedule_hints import (EARLY_END_TIME, VISIT_MINUTES, DEFAULT_VISIT_MINUTES, area_numbers, far_apart_days,
                             target_per_day)
from .proposal_schema import ManualPlace, ModelOutput
from .overseas_places import verify_references
from .chat_schedule import MEALS, arrange_chat_places
from .place_variety import place_kind


PROPOSAL_TTL = timedelta(minutes=30)
MAX_PLACES = 18
# Room kept for other places so a single preference cannot turn the whole trip into one type.
VARIETY_PLACES = 6
SYSTEM_PROMPT = (
    "Return JSON only: {\"candidates\":[{\"changes\":[...]}]}. Use only the opaque refs supplied. "
    "ADD uses a D or M ref. MOVE and REMOVE use an editable I ref. For ADD and MOVE give day_index, sort_order, "
    "start and end local clock times as HH:MM. Use free day/order slots and avoid overlapping occupied times. "
    "Every change needs action and ref. REMOVE has no other fields. Preserve protected items and required places. "
    "day_index and sort_order MUST be positive integers starting at 1, never 0. Use free positive order slots for each day. "
    'Example of one change: {"action":"ADD","ref":"D1","day_index":1,"sort_order":1,"start":"09:00","end":"10:00"}. '
    "Give each added visit the visit_minutes of its place (end = start + visit_minutes) instead of a flat hour. "
    "Respect pace, max_additions_per_day and not_before. Never change an item marked editable=false. "
    "When earliest_start is given, nothing on that day_index may start before that local time; use later days instead. "
    "Fill each planned day up to target_additions_per_day new places when enough places are supplied, never above max_additions_per_day; "
    "do not leave a day with only two places while others are free. Start days between 09:00 and 10:00, vary the start times "
    "between days, leave 20-30 minutes between consecutive places and schedule places whose category is FOOD at a meal time. "
    "Places with the same area number are close to each other: keep places of one area on the same day and do not mix distant areas "
    "on one day. When early_end_days lists a day, every new place that day must end by early_end_by, so give that day fewer places. "
    "A place with preferred_day should be scheduled on that day; with meal, at a fitting meal time "
    "(BREAKFAST 07:30-09:30, LUNCH 11:30-14:00, DINNER 17:30-20:00). "
    "When minimize_walking is true, group places of the same city_slot on the same day and avoid packed days. "
    "Return one to three useful alternatives with at most 12 changes each. When not every preference fits, "
    "satisfy as many as possible instead of giving up: never return an empty candidates list while a day has free "
    "time and an unused place is supplied."
    " A place with priority is something the user wants: 1 is wanted most. Schedule lower priority numbers first and "
    "use places with a higher number or without priority only to fill the remaining slots."
    " When requested_meals is supplied, add a FOOD place at each of those meal times on every planned day "
    "while enough FOOD places are available."
    " When requested_interest_slots are supplied, include places covering the different interest_slots "
    "where schedule capacity permits. A place may cover several slots. These are preferences, not facts to invent."
)


def proposal_status(proposal):
    if (proposal.status in (AIProposal.Status.VALIDATED, AIProposal.Status.REJECTED)
            and proposal.expires_at <= timezone.now()):
        return AIProposal.Status.EXPIRED
    return proposal.status


def eligible_trip(trip):
    return trip.start_date is not None and trip.status not in (Trip.Status.COMPLETED, Trip.Status.CANCELLED)


def editable(item, first_day, not_before=None):
    if (item.status != Itinerary.Status.PLANNED or item.is_fixed
            or item.kind == Itinerary.Kind.FLIGHT or item.day_index < first_day):
        return False
    cutoff = max(not_before, timezone.now()) if not_before else timezone.now()
    return item.start_at >= cutoff if item.start_at else (
        day_date(item.trip, item.day_index) is not None
        and day_date(item.trip, item.day_index) > cutoff.astimezone(
            ZoneInfo(item.start_timezone or item.city.timezone)).date())


def available_places(trip):
    return catalog_queryset().filter(city_id__in=trip.cities.values("city_id"))


def check_request(trip, request_type, constraints):
    if not eligible_trip(trip):
        raise serializers.ValidationError({"trip": "시작일이 있는 활성 여행에서 일정을 제안할 수 있어요."})
    if request_type == AIProposal.RequestType.PERSONALIZE and not CourseCopy.objects.filter(trip=trip).exists():
        raise serializers.ValidationError({"request_type": "가져온 여행에서 개인화를 요청해 주세요."})
    if constraints.from_day_index > trip.duration_days:
        raise serializers.ValidationError({"constraints": "여행 기간 안의 시작 일차를 선택해 주세요."})
    cities = set(trip.cities.values_list("city_id", flat=True))
    if (any(place.city_id not in cities for place in constraints.manual_places)
            or len(constraints.manual_places) + len(constraints.required_destination_ids) > 12):
        raise serializers.ValidationError({"constraints": "여행 도시의 장소를 최대 12곳까지 선택해 주세요."})
    if any(place.day_index and place.day_index > trip.duration_days for place in constraints.manual_places):
        raise serializers.ValidationError({"constraints": "여행 기간 안의 일차를 지정해 주세요."})
    required = set(constraints.required_destination_ids)
    if any(hint.destination_id not in required or hint.day_index > trip.duration_days
           for hint in constraints.day_hints):
        raise serializers.ValidationError({"constraints": "여행 기간 안의 일차와 선택한 장소를 지정해 주세요."})
    if available_places(trip).filter(pk__in=constraints.required_destination_ids).count() != len(
        constraints.required_destination_ids
    ):
        raise serializers.ValidationError({"constraints": "여행 도시의 이용 가능한 관광지를 선택해 주세요."})


def earliest_start(trip, constraints):
    """The same cutoff as not_before, as the local day and clock time the model schedules in."""
    if constraints.not_before is None:
        return {}
    city = trip.cities.select_related("city").first()
    if city is None:
        return {}
    local = max(constraints.not_before, timezone.now()).astimezone(ZoneInfo(city.city.timezone))
    day = (local.date() - trip.start_date).days + 1
    if not 1 <= day <= trip.duration_days:
        return {}
    return {"earliest_start": {"day_index": day, "time": local.strftime("%H:%M")}}


def generation_context(trip, constraints, items, *, place_filter=None, interest_filters=(), recommended_only=False):
    rows = available_places(trip)
    required_places = list(rows.filter(pk__in=constraints.required_destination_ids).order_by("pk"))
    if recommended_only:
        rows = rows.filter(pk__in=constraints.required_destination_ids)
    categories = constraints.preferred_categories
    if constraints.preferred_categories:
        from django.db.models import Q
        rows = rows.filter(Q(category_code__in=categories) | Q(pk__in=constraints.required_destination_ids))
    # Consultation conditions only move places up; other places still fill the remaining slots.
    wanted = set(rows.filter(place_filter).values_list('pk', flat=True)) if place_filter is not None else set()
    pool = ranked_candidates(trip, constraints, items, rows, wanted)
    chosen = list(required_places)
    chosen_ids = {place.pk for place in chosen}
    interest_ids = [set(rows.filter(query).values_list('pk', flat=True)) for query in interest_filters]
    interests = [balanced_queue(place for place in pool if place.pk in ids) for ids in interest_ids]
    while len(chosen) < MAX_PLACES and any(interests):
        for queue in interests:
            while queue and queue[0].pk in chosen_ids:
                queue.popleft()
            if queue and len(chosen) < MAX_PLACES:
                place = queue.popleft()
                chosen.append(place)
                chosen_ids.add(place.pk)
    if constraints.meals:
        # Make sure there is something to eat at the requested meals.
        food = [place for place in balanced_queue(pool) if place.category_code == 'FOOD' and place.pk not in chosen_ids]
        for place in food[:max(0, min(6, len(constraints.meals) * trip.duration_days, MAX_PLACES - len(chosen)))]:
            chosen.append(place)
            chosen_ids.add(place.pk)
    # Wanted places first, then a little variety, then whatever is still left.
    ordered = balanced_queue(pool)
    for queue, limit in (([place for place in ordered if place.preference_tier < OTHER], MAX_PLACES - VARIETY_PLACES),
                         ([place for place in ordered if place.preference_tier == OTHER], MAX_PLACES),
                         (ordered, MAX_PLACES)):
        for place in queue:
            if len(chosen) < limit and place.pk not in chosen_ids:
                chosen.append(place)
                chosen_ids.add(place.pk)
    priorities = {place.pk: place.preference_tier + 1 for place in pool if place.preference_tier < OTHER}
    areas = area_numbers(chosen)
    place_refs = {f"D{index}": place.pk for index, place in enumerate(chosen, 1)}
    item_refs = {f"I{index}": item.pk for index, item in enumerate(items, 1)}
    known_refs = {place_id: ref for ref, place_id in place_refs.items()}
    city_slots = {pk: index for index, pk in enumerate(
        dict.fromkeys(trip.cities.values_list("city_id", flat=True)), 1,
    )}
    # Source names, coordinates, fare data, provider IDs and itinerary notes stay on the server.
    hints = {hint.destination_id: hint for hint in constraints.day_hints}
    place_data = [
        {"ref": ref, "city_slot": city_slots[place.city_id],
         "required": place.pk in constraints.required_destination_ids,
         "category": place.category_code,
         "visit_minutes": VISIT_MINUTES.get(place.category_code, DEFAULT_VISIT_MINUTES),
         **({"area": areas[place.pk]} if place.pk in areas else {}),
         **({'interest_slots': [index for index, ids in enumerate(interest_ids, 1) if place.pk in ids]} if interest_ids else {}),
         **({"priority": priorities[place.pk]} if place.pk in priorities else {}),
         **({"preferred_day": hints[place.pk].day_index, "meal": hints[place.pk].meal} if place.pk in hints else {})}
        for ref, place in zip(place_refs, chosen)
    ]
    place_data.extend({"ref": f"M{index}", "city_slot": city_slots[place.city_id], "required": True,
                       **({"preferred_day": place.day_index, "meal": place.meal} if place.day_index else {})}
                      for index, place in enumerate(constraints.manual_places, 1))
    item_data = [
        {"ref": ref, "city_slot": city_slots.get(item.city_id),
         "editable": editable(item, constraints.from_day_index, constraints.not_before), "day_index": item.day_index,
         "end_day_index": item.end_day_index, "sort_order": item.sort_order,
         "start": item.local_start_time.isoformat() if item.local_start_time else None,
         "end": item.local_end_time.isoformat() if item.local_end_time else None,
         "place_ref": known_refs.get(item.destination_id)}
        for ref, item in zip(item_refs, items)
    ]
    context = {"duration_days": trip.duration_days, "party_size": trip.party_size,
               **({'requested_interest_slots': list(range(1, len(interest_ids) + 1))} if interest_ids else {}),
               "start_date": trip.start_date.isoformat() if trip.start_date else None,
               "city_timezones": {city_slots[visit.city_id]: visit.city.timezone
                                  for visit in trip.cities.select_related("city")},
               "from_day_index": constraints.from_day_index, "pace": constraints.pace,
               "max_additions_per_day": {"RELAXED": 3, "BALANCED": 5, "ACTIVE": 8}[constraints.pace],
               "target_additions_per_day": target_per_day(
                   constraints.pace, trip.duration_days - constraints.from_day_index + 1),
               **({"requested_meals": constraints.meals} if constraints.meals else {}),
               **({"early_end_days": constraints.early_end_days, "early_end_by": EARLY_END_TIME.strftime("%H:%M")}
                  if constraints.early_end_days else {}),
               "not_before": constraints.not_before.isoformat() if constraints.not_before else None,
               **earliest_start(trip, constraints),
               "minimize_walking": constraints.minimize_walking,
               "places": place_data, "items": item_data}
    return context, place_refs, item_refs


def meal_missing(trip, constraints, items, meal):
    """True when a planned day has no eating place at this meal time."""
    opening, closing = MEALS[meal]
    named = {place.name for place in constraints.manual_places if place.meal == meal}
    days = set(range(constraints.from_day_index, trip.duration_days + 1))
    if meal == 'DINNER':
        days -= set(constraints.early_end_days)
    for item in items:
        start = item.local_start_time
        if (item.day_index not in days or item.status == Itinerary.Status.CANCELLED or start is None
                or not opening <= start.hour * 60 + start.minute <= closing):
            continue
        if (item.title in named or place_kind(item.title) == 'FOOD'
                or (item.destination_id and item.destination.category_code == 'FOOD')):
            days.discard(item.day_index)
    return bool(days)


@dataclass
class ScheduleCandidate:
    items: dict
    changes: list = field(default_factory=list)
    removed: set = field(default_factory=set)
    issues: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def evaluate_candidate(trip, constraints, changes):
    items = {item.pk: item for item in trip.itineraries.select_related("city", "flight").all()}
    candidate = ScheduleCandidate(items.copy())
    cutoff = max(constraints.not_before, timezone.now()) if constraints.not_before else timezone.now()
    additions = defaultdict(int)
    seen = set()
    place_ids = {change["destination_id"] for change in changes if change["action"] == "ADD" and "destination_id" in change}
    places = available_places(trip).in_bulk(place_ids)
    for index, change in enumerate(changes, 1):
        external_id = None
        kakao = {}
        action = change["action"]
        item_id = change.get("itinerary_id")
        current = items.get(item_id)
        if action != "ADD":
            if current is None or item_id in seen or not editable(current, constraints.from_day_index, cutoff):
                candidate.issues.append("ITINERARY_PROTECTED")
                continue
            seen.add(item_id)
        if action == "REMOVE":
            if Expense.objects.filter(itinerary_id=item_id).exists() or VisitRecord.objects.filter(
                itinerary_id=item_id
            ).exists():
                candidate.issues.append("ITINERARY_HAS_RECORDS")
                continue
            candidate.removed.add(item_id)
            candidate.items.pop(item_id)
            continue
        fields = {"day_index": change["day_index"], "end_day_index": change["day_index"],
                  "sort_order": change["sort_order"], "local_start_time": change["start"],
                  "local_end_time": change["end"], "start_utc_offset_minutes": change.get("start_offset_minutes"),
                  "end_utc_offset_minutes": change.get("end_offset_minutes")}
        if change["day_index"] < constraints.from_day_index:
            candidate.issues.append("DAY_OUTSIDE_REQUEST")
            continue
        if action == "ADD":
            if "manual_place" in change:
                try:
                    manual = ManualPlace.model_validate(change["manual_place"])
                except SchemaError:
                    candidate.issues.append("DESTINATION_UNAVAILABLE")
                    continue
                if manual not in constraints.manual_places or not trip.cities.filter(city_id=manual.city_id).exists():
                    candidate.issues.append("DESTINATION_UNAVAILABLE")
                    continue
                fields.update(city_id=manual.city_id, title=manual.name,
                              private_note="AI 제안 장소 · 위치와 운영 여부 미확인")
                external_id = manual.google_place_id
                kakao = kakao_reference(manual.kakao_place_id)
                candidate.warnings.append("OPENING_HOURS_UNVERIFIED" if external_id or kakao else "UNVERIFIED_PLACE")
            else:
                place = places.get(change.get("destination_id"))
                if place is None:
                    candidate.issues.append("DESTINATION_UNAVAILABLE")
                    continue
                fields.update(city_id=place.city_id, destination_id=place.pk)
        elif current.destination_id and not available_places(trip).filter(pk=current.destination_id).exists():
            candidate.issues.append("DESTINATION_UNAVAILABLE")
            continue
        serializer = ItinerarySerializer(
            current, data=fields, partial=current is not None, context={"trip": trip, "check_slot": False},
        )
        if not serializer.is_valid() or (serializer.validated_data["start_at"] is not None
                                         and serializer.validated_data["start_at"] == serializer.validated_data["end_at"]):
            candidate.issues.append("INVALID_ITINERARY_TIME_OR_LOCATION")
            continue
        values = serializer.validated_data
        if external_id:
            values['google_place_id'] = external_id
            values['private_note'] = '상담 장소 · Google 장소 연결 · 운영 여부 미확인'
        if kakao:
            values.update(kakao, private_note='상담 장소 · 카카오맵 장소 연결 · 운영 여부 미확인')
        if ((values["start_at"] is not None and values["start_at"] < cutoff)
                or (values["start_at"] is None and day_date(trip, values['day_index'])
                    <= cutoff.astimezone(ZoneInfo(values['start_timezone'])).date())):
            candidate.issues.append("BEFORE_ALLOWED_TIME")
            continue
        if action == "ADD":
            additions[change["day_index"]] += 1
            if additions[change["day_index"]] > {"RELAXED": 3, "BALANCED": 5, "ACTIVE": 8}[constraints.pace]:
                candidate.issues.append("PACE_LIMIT_EXCEEDED")
                continue
        if current is not None and all(getattr(current, name) == value for name, value in values.items()):
            candidate.issues.append("NO_CHANGE")
            continue
        if current is None:
            final = Itinerary(pk=-index, trip=trip, **values)
        else:
            final = Itinerary(**{f.attname: getattr(current, f.attname) for f in Itinerary._meta.concrete_fields})
            for name, value in values.items():
                setattr(final, name, value)
        flight_issue = flight_window_issue(items.values(), final, **buffer_values(constraints))
        if flight_issue:
            candidate.issues.append(flight_issue)
            continue
        candidate.items[final.pk] = final
        candidate.changes.append((current, values))
    normalize_flight_day_orders(candidate, items)
    slots = {(item.day_index, item.sort_order) for item in candidate.items.values()}
    if len(slots) != len(candidate.items):
        candidate.issues.append("DUPLICATE_SLOT")
    if not set(constraints.required_destination_ids).issubset(
        {item.destination_id for item in candidate.items.values() if item.status != Itinerary.Status.CANCELLED}
    ):
        candidate.issues.append("REQUIRED_DESTINATION_MISSING")
    for place in constraints.manual_places:
        if not any(item.city_id == place.city_id and item.title == place.name
                   and (not place.google_place_id or item.google_place_id == place.google_place_id)
                   and item.status != Itinerary.Status.CANCELLED for item in candidate.items.values()):
            candidate.issues.append("REQUIRED_MANUAL_PLACE_MISSING")
    for current, values in candidate.changes:
        if (values["day_index"] in constraints.early_end_days and values.get("local_end_time") is not None
                and values["local_end_time"] > EARLY_END_TIME):
            candidate.warnings.append("EARLY_END_NOT_MET")
            break
    added = [(change["day_index"], places[change["destination_id"]]) for change in changes
             if change["action"] == "ADD" and change.get("destination_id") in places]
    if far_apart_days(added, constraints.minimize_walking):
        candidate.warnings.append("FAR_APART_SAME_DAY")
    for hint in constraints.day_hints:
        placed = [item for item in candidate.items.values()
                  if item.destination_id == hint.destination_id and item.status != Itinerary.Status.CANCELLED]
        if placed and not any(item.day_index == hint.day_index for item in placed):
            candidate.warnings.append("DAY_HINT_NOT_MET")
    for place in constraints.manual_places:
        if place.day_index and not any(
            item.city_id == place.city_id and item.title == place.name and item.day_index == place.day_index
            for item in candidate.items.values() if item.status != Itinerary.Status.CANCELLED
        ) and any(item.city_id == place.city_id and item.title == place.name for item in candidate.items.values()):
            candidate.warnings.append("DAY_HINT_NOT_MET")
    candidate.warnings.extend(f'{meal}_NOT_INCLUDED' for meal in constraints.meals
                              if meal_missing(trip, constraints, candidate.items.values(), meal))
    validation = validate_schedule(candidate.items.values())
    candidate.issues.extend(conflict["code"] for conflict in validation["conflicts"])
    candidate.warnings.extend(warning["code"] for warning in validation["warnings"])
    return candidate


def translate_changes(model_candidate, place_refs, item_refs, manual_refs=None):
    changes = []
    for operation in model_candidate.changes:
        change = operation.model_dump(mode="json", exclude={"ref"})
        if operation.action == "ADD" and operation.ref in (manual_refs or {}):
            change["manual_place"] = manual_refs[operation.ref]
            changes.append(change)
            continue
        references = place_refs if operation.action == "ADD" else item_refs
        if operation.ref not in references:
            return []
        field_name = "destination_id" if operation.action == "ADD" else "itinerary_id"
        change[field_name] = references[operation.ref]
        changes.append(change)
    return changes


def generate_proposal(trip, request_type, reason, constraints, version, *, on_created=None, place_filter=None, interest_filters=(), external_checked=False, recommended_only=False, recommendation_types=None, allow_similar=False):
    if version != trip.plan_version:
        raise PlanConflict()
    check_request(trip, request_type, constraints)
    if not external_checked:
        verify_references(trip, constraints.manual_places)
    items = list(trip.itineraries.all())
    context, place_refs, item_refs = generation_context(trip, constraints, items, place_filter=place_filter,
                                                       interest_filters=interest_filters, recommended_only=recommended_only)
    manual_refs = {f"M{index}": place.model_dump(mode="json")
                   for index, place in enumerate(constraints.manual_places, 1)}
    context.update(request_type=request_type, request_reason=reason)
    calendar_changes = None
    if recommended_only:
        calendar_changes = arrange_chat_places(trip, constraints, items, context, place_refs, manual_refs, evaluate_candidate,
                                               recommendation_types=recommendation_types, allow_similar=allow_similar)
        # Optional suggestions that cannot fit remain candidates, never required-place errors.
        from .place_matching import key
        optional = recommendation_types or {}
        added = {('D', change['destination_id']) if change.get('destination_id') else
                 ('M', key(change['manual_place']['name'])) for change in calendar_changes}
        constraints.required_destination_ids = [identifier for identifier in constraints.required_destination_ids
                                                if ('D', identifier) not in optional or ('D', identifier) in added]
        constraints.manual_places = [place for place in constraints.manual_places
                                     if ('M', key(place.name)) not in optional or ('M', key(place.name)) in added]
        output = ModelOutput(candidates=[])
    elif not context["places"] and not any(item["editable"] for item in context["items"]):
        # No eligible places or editable items: return the existing empty-draft
        # result directly instead of asking the model to invent a destination.
        output = ModelOutput(candidates=[])
    else:
        reply = request_reply([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ], json_output=True, max_output_tokens=3600)
        try:
            output = ModelOutput.model_validate_json(reply)
        except SchemaError:
            error = APIException()
            error.status_code = 502
            raise error from None

    with transaction.atomic():
        if not Trip.objects.filter(pk=trip.pk, user=trip.user, plan_version=version).update(
            plan_version=F("plan_version"),
        ):
            raise PlanConflict()
        rows = []
        alternatives = [calendar_changes] if calendar_changes is not None else [
            translate_changes(model_candidate, place_refs, item_refs, manual_refs) for model_candidate in output.candidates]
        for changes in alternatives:
            if request_type == AIProposal.RequestType.REPLAN and calendar_changes is None:
                # A replan keeps the usable part of a draft when the model also filled hours already gone.
                late = [change for change in changes
                        if "BEFORE_ALLOWED_TIME" not in evaluate_candidate(trip, constraints, [change]).issues]
                if changes and not late:
                    rows.append({"key": str(len(rows) + 1), "changes": [], "selectable": False,
                                 "issues": ["BEFORE_ALLOWED_TIME"], "warnings": []})
                    continue
                changes = late
            if not changes:
                empty_issue = ('CHAT_NO_NEW_PLACES' if not evaluate_candidate(trip, constraints, []).issues
                               else 'CHAT_SCHEDULE_UNAVAILABLE') if calendar_changes is not None else 'UNKNOWN_REFERENCE'
                rows.append({"key": str(len(rows) + 1), "changes": [], "selectable": False,
                             "issues": [empty_issue], "warnings": []})
                continue
            if any(row["changes"] == changes for row in rows):
                continue
            candidate = evaluate_candidate(trip, constraints, changes)
            rows.append({
                "key": str(len(rows) + 1), "changes": changes, "selectable": not candidate.issues,
                "issues": list(dict.fromkeys(candidate.issues)), "warnings": list(dict.fromkeys(candidate.warnings)),
            })
        proposal = AIProposal.objects.create(
            trip=trip, request_type=request_type, request_reason=reason, base_plan_version=version,
            constraints=constraints.model_dump(mode="json"), candidates=rows,
            expires_at=timezone.now() + PROPOSAL_TTL,
            status=AIProposal.Status.VALIDATED if any(row["selectable"] for row in rows) else AIProposal.Status.REJECTED,
        )
        if on_created is not None:
            on_created(proposal)
        return proposal
