import json
from dataclasses import dataclass, field
from collections import defaultdict, deque
from datetime import timedelta
from decimal import Decimal
from itertools import pairwise

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from pydantic import ValidationError as SchemaError
from rest_framework import serializers
from rest_framework.exceptions import APIException

from community.models import CourseCopy
from destinations.catalog import catalog_queryset
from records.models import Expense, VisitRecord
from transport.search import group_amount
from transport.segments import effective_status, trip_segments
from trips.itineraries import ItinerarySerializer
from trips.models import Itinerary, Trip
from trips.scheduling import validate_schedule
from trips.versioning import PlanConflict

from .chat import request_reply
from .models import AIProposal
from .proposal_schema import Constraints, ModelOutput


PROPOSAL_TTL = timedelta(minutes=30)
MAX_PLACES = 18
SYSTEM_PROMPT = (
    "Return JSON only: {\"candidates\":[{\"changes\":[...]}]}. Use only the opaque refs supplied. "
    "ADD uses a D ref. MOVE and REMOVE use an editable I ref. For ADD and MOVE give day_index, sort_order, "
    "start and end local clock times as HH:MM. Use free day/order slots and avoid overlapping occupied times. "
    "Every change needs action and ref. REMOVE has no other fields. Preserve protected items and required places. "
    "Return one to three useful alternatives with at most 12 changes each, or an empty candidates list."
)


def proposal_status(proposal):
    if (proposal.status in (AIProposal.Status.VALIDATED, AIProposal.Status.REJECTED)
            and proposal.expires_at <= timezone.now()):
        return AIProposal.Status.EXPIRED
    return proposal.status


def eligible_trip(trip):
    return trip.start_date is not None and trip.status not in (Trip.Status.COMPLETED, Trip.Status.CANCELLED)


def editable(item, first_day):
    return (item.status == Itinerary.Status.PLANNED and not item.is_fixed
            and item.kind != Itinerary.Kind.FLIGHT and item.day_index >= first_day)


def available_places(trip):
    return catalog_queryset().filter(city_id__in=trip.cities.values("city_id"))


def check_request(trip, request_type, constraints):
    if not eligible_trip(trip):
        raise serializers.ValidationError({"trip": "시작일이 있는 활성 여행에서 일정을 제안할 수 있어요."})
    if request_type == AIProposal.RequestType.PERSONALIZE and not CourseCopy.objects.filter(trip=trip).exists():
        raise serializers.ValidationError({"request_type": "가져온 여행에서 개인화를 요청해 주세요."})
    if constraints.from_day_index > trip.duration_days:
        raise serializers.ValidationError({"constraints": "여행 기간 안의 시작 일차를 선택해 주세요."})
    if available_places(trip).filter(pk__in=constraints.required_destination_ids).count() != len(
        constraints.required_destination_ids
    ):
        raise serializers.ValidationError({"constraints": "여행 도시의 이용 가능한 관광지를 선택해 주세요."})


def generation_context(trip, constraints, items):
    rows = available_places(trip)
    required_places = list(rows.filter(pk__in=constraints.required_destination_ids).order_by("pk"))
    profile = getattr(trip.user, "travel_profile", None)
    categories = profile.preferred_categories if profile else []
    groups = defaultdict(deque)
    for place in rows.exclude(pk__in=constraints.required_destination_ids).order_by("pk"):
        groups[(place.city_id, place.category_code)].append(place)
    # Preferences influence ordering without removing food, outdoor or other cities entirely.
    keys = sorted(groups, key=lambda key: (key[1] not in categories, key[0], key[1]))
    chosen = list(required_places)
    while len(chosen) < MAX_PLACES and any(groups.values()):
        for key in keys:
            if groups[key] and len(chosen) < MAX_PLACES:
                chosen.append(groups[key].popleft())
    place_refs = {f"D{index}": place.pk for index, place in enumerate(chosen, 1)}
    item_refs = {f"I{index}": item.pk for index, item in enumerate(items, 1)}
    known_refs = {place_id: ref for ref, place_id in place_refs.items()}
    city_slots = {pk: index for index, pk in enumerate(
        dict.fromkeys(trip.cities.values_list("city_id", flat=True)), 1,
    )}
    # Source names, coordinates, fare data, provider IDs and itinerary notes stay on the server.
    place_data = [
        {"ref": ref, "city_slot": city_slots[place.city_id],
         "required": place.pk in constraints.required_destination_ids}
        for ref, place in zip(place_refs, chosen)
    ]
    item_data = [
        {"ref": ref, "editable": editable(item, constraints.from_day_index), "day_index": item.day_index,
         "end_day_index": item.end_day_index, "sort_order": item.sort_order,
         "start": item.local_start_time.isoformat() if item.local_start_time else None,
         "end": item.local_end_time.isoformat() if item.local_end_time else None,
         "place_ref": known_refs.get(item.destination_id)}
        for ref, item in zip(item_refs, items)
    ]
    context = {"duration_days": trip.duration_days, "party_size": trip.party_size,
               "from_day_index": constraints.from_day_index, "places": place_data, "items": item_data}
    return context, place_refs, item_refs


@dataclass
class ScheduleCandidate:
    items: dict
    changes: list = field(default_factory=list)
    removed: set = field(default_factory=set)
    issues: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    known_cost: Decimal | None = None


def evaluate_candidate(trip, constraints, changes):
    items = {item.pk: item for item in trip.itineraries.select_related("city", "flight").all()}
    candidate = ScheduleCandidate(items.copy())
    seen = set()
    place_ids = {change["destination_id"] for change in changes if change["action"] == "ADD"}
    places = available_places(trip).in_bulk(place_ids)
    for index, change in enumerate(changes, 1):
        action = change["action"]
        item_id = change.get("itinerary_id")
        current = items.get(item_id)
        if action != "ADD":
            if current is None or item_id in seen or not editable(current, constraints.from_day_index):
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
            place = places.get(change["destination_id"])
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
        if not serializer.is_valid() or serializer.validated_data["start_at"] == serializer.validated_data["end_at"]:
            candidate.issues.append("INVALID_ITINERARY_TIME_OR_LOCATION")
            continue
        values = serializer.validated_data
        if current is not None and all(getattr(current, name) == value for name, value in values.items()):
            candidate.issues.append("NO_CHANGE")
            continue
        if current is None:
            final = Itinerary(pk=-index, trip=trip, **values)
        else:
            final = Itinerary(**{f.attname: getattr(current, f.attname) for f in Itinerary._meta.concrete_fields})
            for name, value in values.items():
                setattr(final, name, value)
        candidate.items[final.pk] = final
        candidate.changes.append((current, values))
    slots = {(item.day_index, item.sort_order) for item in candidate.items.values()}
    if len(slots) != len(candidate.items):
        candidate.issues.append("DUPLICATE_SLOT")
    if not set(constraints.required_destination_ids).issubset(
        {item.destination_id for item in candidate.items.values() if item.status != Itinerary.Status.CANCELLED}
    ):
        candidate.issues.append("REQUIRED_DESTINATION_MISSING")
    validation = validate_schedule(candidate.items.values())
    candidate.issues.extend(conflict["code"] for conflict in validation["conflicts"])
    candidate.warnings.extend(warning["code"] for warning in validation["warnings"])
    evaluate_budget(trip, constraints, candidate)
    return candidate


def evaluate_budget(trip, constraints, candidate):
    changed = {current.pk for current, _ in candidate.changes if current is not None}
    active = sorted((item for item in candidate.items.values() if item.status != Itinerary.Status.CANCELLED),
                    key=lambda item: (item.day_index, item.sort_order, item.pk))
    unchanged_pairs = {(start.pk, end.pk) for start, end in pairwise(active)
                       if start.pk > 0 and end.pk > 0 and not ({start.pk, end.pk} & changed)}
    now = timezone.now()
    amounts = [
        group_amount(segment.amount, segment.cost_basis, trip.party_size)
        for segment in trip_segments(trip).filter(currency_id=trip.base_currency_id, party_size_snapshot=trip.party_size)
        if (segment.from_itinerary_id, segment.to_itinerary_id) in unchanged_pairs
        and effective_status(segment, now) != "STALE"
    ]
    amounts.extend(item.flight.estimated_amount for item in active
                   if item.kind == Itinerary.Kind.FLIGHT and hasattr(item, "flight")
                   and item.flight.currency_id == trip.base_currency_id)
    known = [amount for amount in amounts if amount is not None]
    if known:
        candidate.known_cost = sum(known, Decimal("0"))
    limit = constraints.budget
    if trip.budget_is_hard_limit:
        limit = trip.budget if limit is None else min(limit, trip.budget)
    if limit is not None:
        candidate.issues.append("BUDGET_EXCEEDED" if candidate.known_cost is not None
                                and candidate.known_cost > limit else "BUDGET_UNVERIFIED")
    candidate.warnings.append("TOTAL_COST_UNVERIFIED")


def translate_changes(model_candidate, place_refs, item_refs):
    changes = []
    for operation in model_candidate.changes:
        change = operation.model_dump(mode="json", exclude={"ref"})
        references = place_refs if operation.action == "ADD" else item_refs
        if operation.ref not in references:
            return []
        field_name = "destination_id" if operation.action == "ADD" else "itinerary_id"
        change[field_name] = references[operation.ref]
        changes.append(change)
    return changes


def generate_proposal(trip, request_type, reason, constraints, version):
    if version != trip.plan_version:
        raise PlanConflict()
    check_request(trip, request_type, constraints)
    items = list(trip.itineraries.all())
    context, place_refs, item_refs = generation_context(trip, constraints, items)
    context.update(request_type=request_type, request_reason=reason)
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
        for model_candidate in output.candidates:
            changes = translate_changes(model_candidate, place_refs, item_refs)
            if not changes:
                rows.append({"key": str(len(rows) + 1), "changes": [], "selectable": False,
                             "issues": ["UNKNOWN_REFERENCE"], "warnings": []})
                continue
            if any(row["changes"] == changes for row in rows):
                continue
            candidate = evaluate_candidate(trip, constraints, changes)
            rows.append({
                "key": str(len(rows) + 1), "changes": changes, "selectable": not candidate.issues,
                "issues": list(dict.fromkeys(candidate.issues)), "warnings": list(dict.fromkeys(candidate.warnings)),
                "known_cost": str(candidate.known_cost) if candidate.known_cost is not None else None,
                "currency_code": trip.base_currency_id,
            })
        return AIProposal.objects.create(
            trip=trip, request_type=request_type, request_reason=reason, base_plan_version=version,
            constraints=constraints.model_dump(mode="json"), candidates=rows,
            expires_at=timezone.now() + PROPOSAL_TTL,
            status=AIProposal.Status.VALIDATED if any(row["selectable"] for row in rows) else AIProposal.Status.REJECTED,
        )
