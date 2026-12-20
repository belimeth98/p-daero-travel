from collections import defaultdict

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from transport.segments import invalidate_segments
from trips.models import Itinerary
from trips.versioning import PlanConflict, change_plan

from .models import AIProposal
from .proposal_schema import Constraints
from .proposals import eligible_trip, evaluate_candidate, proposal_status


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


def approve_proposal(trip, proposal, key, version):
    if proposal.status == AIProposal.Status.APPROVED:
        if proposal.selected_key == key:
            return proposal
        raise ProposalConflict()

    try:
        with change_plan(trip, version, recalculate=True):
            locked = trip.ai_proposals.select_for_update().get(pk=proposal.pk)
            if (proposal_status(locked) != AIProposal.Status.VALIDATED
                    or locked.base_plan_version != version or not eligible_trip(trip)):
                raise ProposalConflict()
            chosen = next((row for row in locked.candidates if row["key"] == key and row["selectable"]), None)
            if chosen is None:
                raise ProposalConflict()
            candidate = evaluate_candidate(trip, Constraints.model_validate(locked.constraints), chosen["changes"])
            if candidate.issues:
                raise ProposalConflict()
            locked.before_snapshot, locked.after_snapshot = apply_candidate(trip, candidate)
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
