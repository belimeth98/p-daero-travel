from collections import defaultdict

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers

from transport.segments import invalidate_segments
from trips.day_order import order_day
from trips.models import Itinerary
from trips.airport_buffers import buffer_values
from trips.journey_boundaries import ensure_journey_boundaries
from trips.travel_validation import validate_trip_schedule
from trips.versioning import PlanConflict, change_plan

from .models import AIProposal
from .proposal_schema import Constraints
from .proposals import eligible_trip, evaluate_candidate, proposal_status
from .overseas_places import verify_references


class ProposalConflict(PlanConflict):
    api_error = ("PROPOSAL_CONFLICT", "제안 상태나 여행 조건이 바뀌었어요. 새 제안을 조회해 주세요.")


PENDING = (AIProposal.Status.VALIDATED, AIProposal.Status.REJECTED)


def snapshot(items):
    rows = []
    for item in sorted(items, key=lambda row: (row.day_index, row.sort_order, row.pk)):
        rows.append({
            "id": item.pk, "city_id": item.city_id, "destination_id": item.destination_id,
            "day_index": item.day_index, "end_day_index": item.end_day_index, "sort_order": item.sort_order,
            "local_start_time": item.local_start_time.isoformat() if item.local_start_time else None,
            "local_end_time": item.local_end_time.isoformat() if item.local_end_time else None,
            "start_timezone": item.start_timezone, "end_timezone": item.end_timezone,
        })
    return {"items": rows}


def apply_candidate(trip, candidate):
    moved = [(item, values) for item, values in candidate.changes if item is not None]
    before = snapshot([item for item, _ in moved] + list(trip.itineraries.filter(pk__in=candidate.removed)))
    trip.itineraries.filter(pk__in=candidate.removed).delete()
    reserved = defaultdict(set)
    for day, order in trip.itineraries.values_list("day_index", "sort_order"):
        reserved[day].add(order)
    for item in candidate.items.values():
        reserved[item.day_index].add(item.sort_order)
    # Occupied slots need to be cleared before final writes, including when two items swap slots.
    for item, _ in moved:
        slots = reserved[item.day_index]
        temporary_order = next(order for order in range(1, len(slots) + 2) if order not in slots)
        slots.add(temporary_order)
        Itinerary.objects.filter(pk=item.pk).update(sort_order=temporary_order)

    saved = []
    for item, values in candidate.changes:
        if item is None:
            saved.append(trip.itineraries.create(**values))
        else:
            for name, value in values.items():
                setattr(item, name, value)
            item.save(update_fields=[*values, "updated_at"])
            saved.append(item)
    invalidate_segments(trip, itinerary_ids=[item.pk for item, _ in moved])
    return before, snapshot(saved)


def order_approved_days(trip, proposal):
    """Put the days a draft touched in clock order and keep the change history accurate."""
    affected = {row['id'] for row in proposal.after_snapshot['items']}
    recorded = {row['id'] for row in proposal.before_snapshot['items']}
    for day in sorted({row['day_index'] for row in proposal.after_snapshot['items']}):
        moved, identifiers = order_day(trip, day)
        proposal.before_snapshot['items'].extend(snapshot(
            [item for item in moved if item.pk not in recorded | affected])['items'])
        recorded |= identifiers
        affected |= identifiers
    proposal.after_snapshot = snapshot(trip.itineraries.filter(pk__in=affected))


class EditsRejected(serializers.ValidationError):
    pass


class ScheduleRejected(serializers.ValidationError):
    api_error = ('SCHEDULE_VALIDATION_FAILED', '일정 간 이동시간이 부족해요. 시간을 수정한 뒤 다시 확정해 주세요.')


def with_edits(changes, edits):
    """Apply the user's removals, reordering and time edits to a stored candidate before it is validated and applied.

    An edit either names a position in the candidate (``index``) or an existing itinerary (``itinerary_id``),
    which becomes a move. An edit can drop that entry (``remove``) or change its day, order and local times;
    everything else comes from the candidate.
    """
    result = [dict(change) for change in changes]
    targeted = {change["itinerary_id"] for change in result if "itinerary_id" in change}
    seen = set()
    dropped = set()
    for edit in edits:
        if edit.get("remove"):
            if "index" in edit:
                index = edit["index"]
                if index in seen or index >= len(result) or result[index]["action"] == "REMOVE":
                    raise EditsRejected({"edits": "수정할 수 없는 일정이 포함됐어요."})
                seen.add(index)
                if result[index]["action"] == "ADD":
                    dropped.add(index)
                else:
                    result[index] = {"action": "REMOVE", "itinerary_id": result[index]["itinerary_id"]}
            else:
                item_id = edit["itinerary_id"]
                if item_id in targeted:
                    raise EditsRejected({"edits": "같은 일정을 두 번 수정할 수 없어요."})
                targeted.add(item_id)
                result.append({"action": "REMOVE", "itinerary_id": item_id})
            continue
        values = {name: edit[name] for name in ("day_index", "sort_order", "start", "end")}
        values["start_offset_minutes"] = values["end_offset_minutes"] = None
        if "index" in edit:
            if edit["index"] in seen or edit["index"] >= len(result) or result[edit["index"]]["action"] == "REMOVE":
                raise EditsRejected({"edits": "수정할 수 없는 일정이 포함됐어요."})
            seen.add(edit["index"])
            result[edit["index"]].update(values)
        else:
            item_id = edit["itinerary_id"]
            if item_id in targeted:
                raise EditsRejected({"edits": "같은 일정을 두 번 수정할 수 없어요."})
            targeted.add(item_id)
            result.append({"action": "MOVE", "itinerary_id": item_id, **values})
    return [change for index, change in enumerate(result) if index not in dropped]


def released(trip, constraints, changes, edits):
    """A place the user takes out is no longer required, whatever the chat asked for earlier."""
    destinations, titles = set(), set()
    removed_items = []
    for edit in edits:
        if not edit.get("remove"):
            continue
        if "itinerary_id" in edit:
            removed_items.append(edit["itinerary_id"])
        elif edit["index"] < len(changes):
            change = changes[edit["index"]]
            if change["action"] != "ADD":
                removed_items.append(change["itinerary_id"])
            elif change.get("manual_place"):
                titles.add(change["manual_place"]["name"])
            else:
                destinations.add(change.get("destination_id"))
    for destination_id, title in trip.itineraries.filter(pk__in=removed_items).values_list("destination_id", "title"):
        destinations.add(destination_id)
        titles.add(title)
    if not destinations and not titles:
        return constraints
    return constraints.model_copy(update={
        "required_destination_ids": [pk for pk in constraints.required_destination_ids if pk not in destinations],
        "day_hints": [hint for hint in constraints.day_hints if hint.destination_id not in destinations],
        "manual_places": [place for place in constraints.manual_places if place.name not in titles],
    })


def approve_proposal(trip, proposal, key, version, edits=(), *, include_journey_boundaries=True):
    if proposal.status == AIProposal.Status.APPROVED:
        if proposal.selected_key == key:
            return proposal
        raise ProposalConflict()

    # External lookups happen before acquiring the plan write lock. The version and local
    # protections are checked again inside change_plan before any schedule is applied.
    validation = None
    if (trip.plan_version == version and proposal.base_plan_version == version
            and proposal_status(proposal) == AIProposal.Status.VALIDATED and eligible_trip(trip)):
        chosen = next((row for row in proposal.candidates if row['key'] == key and row['selectable']), None)
        if chosen is not None:
            changes = with_edits(chosen['changes'], edits) if edits else chosen['changes']
            constraints = released(trip, Constraints.model_validate(proposal.constraints), chosen['changes'], edits)
            verify_references(trip, constraints.manual_places)
            candidate = evaluate_candidate(trip, constraints, changes)
            if not candidate.issues:
                validation = validate_trip_schedule(trip, candidate.items.values(), airport_buffers=buffer_values(constraints))
                if validation['conflicts']:
                    raise ScheduleRejected({'validation': validation})

    try:
        with change_plan(trip, version, recalculate=True):
            locked = trip.ai_proposals.select_for_update().get(pk=proposal.pk)
            if (proposal_status(locked) != AIProposal.Status.VALIDATED
                    or locked.base_plan_version != version or not eligible_trip(trip)):
                raise ProposalConflict()
            chosen = next((row for row in locked.candidates if row["key"] == key and row["selectable"]), None)
            if chosen is None:
                raise ProposalConflict()
            changes = with_edits(chosen["changes"], edits) if edits else chosen["changes"]
            constraints = released(trip, Constraints.model_validate(locked.constraints), chosen["changes"], edits)
            candidate = evaluate_candidate(trip, constraints, changes)
            if candidate.issues:
                if edits:
                    raise EditsRejected({"edits": sorted(set(candidate.issues))})
                raise ProposalConflict()
            locked.before_snapshot, locked.after_snapshot = apply_candidate(trip, candidate)
            if include_journey_boundaries:
                shifted, boundary_ids = ensure_journey_boundaries(trip)
                original_ids = {row['id'] for row in locked.before_snapshot['items']}
                added_ids = {row['id'] for row in locked.after_snapshot['items']} - original_ids
                locked.before_snapshot['items'].extend(snapshot([
                    item for item in shifted if item.pk not in original_ids | added_ids])['items'])
                affected = boundary_ids | {row['id'] for row in locked.after_snapshot['items']}
                locked.after_snapshot = snapshot(trip.itineraries.filter(pk__in=affected))
            order_approved_days(trip, locked)
            locked.approved_at = timezone.now()
            if locked.approved_at >= locked.expires_at:
                raise ProposalConflict()
            locked.status = AIProposal.Status.APPROVED
            locked.selected_key = key
            locked.applied_plan_version = trip.plan_version
            locked.save(update_fields=[
                "before_snapshot", "after_snapshot", "approved_at", "status", "selected_key",
                "applied_plan_version", "updated_at",
            ])
            return locked
    except PlanConflict:
        previous = trip.ai_proposals.filter(pk=proposal.pk, status=AIProposal.Status.APPROVED,
                                            selected_key=key).first()
        if previous is not None:
            return previous
        raise


@transaction.atomic
def cancel_proposal(trip, proposal):
    now = timezone.now()
    proposals = trip.ai_proposals.filter(pk=proposal.pk)
    proposals.filter(status__in=PENDING, expires_at__gt=now).update(status=AIProposal.Status.CANCELLED, updated_at=now)
    current = get_object_or_404(proposals)
    if current.status != AIProposal.Status.CANCELLED:
        raise ProposalConflict()
    return current
