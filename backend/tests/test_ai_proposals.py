import json
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.contrib.sessions.models import Session
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from assistant.approval import approve_proposal
from assistant.models import AIProposal
from destinations.models import Destination
from transport.models import RouteSegment
from trips.versioning import PlanConflict, change_plan
from trips.models import Itinerary, Trip

from .test_route_search import NOW, route_option, successful, transport_stub
from .test_trips import TripApiTestCase


class ProposalApiTestCase(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip()
        self.tid = self.trip["id"]
        self.url = reverse("ai-proposal-list", args=[self.tid])
        self.place = Destination.objects.create(provider="TOURAPI", external_id="synthetic-secret-source-id",
                                                 city=self.seoul, name="공급원 관광지 이름")

    def add(self, **options):
        return {"action": "ADD", "ref": "D1", "day_index": 1, "sort_order": 1,
                "start": "10:00", "end": "11:00", **options}

    def propose(self, alternatives=None, **options):
        choices = [{"changes": [self.add()]}] if alternatives is None else alternatives
        with patch("assistant.proposals.request_reply", return_value=json.dumps({"candidates": choices})):
            return self.client.post(self.url, {
                "request_type": "GENERATE", "expected_plan_version": 1, **options,
            }, format="json")

    def itinerary(self, **options):
        values = {"trip_id": self.tid, "city": self.seoul, "title": "개인 일정 제목", "kind": "VISIT",
                  "day_index": 1, "end_day_index": 1, "sort_order": 2, "start_timezone": "Asia/Seoul",
                  "end_timezone": "Asia/Seoul", "private_note": "비공개 메모", **options}
        return Itinerary.objects.create(**values)


class ProposalGenerationTests(ProposalApiTestCase):
    def test_no_available_places_returns_empty_rejected_draft_without_ai_call(self):
        self.place.is_active = False
        self.place.save(update_fields=['is_active'])
        with patch('assistant.proposals.request_reply') as provider:
            response = self.client.post(self.url, {'request_type': 'GENERATE', 'expected_plan_version': 1}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['status'], 'REJECTED')
        self.assertEqual(response.data['candidates'], [])
        provider.assert_not_called()
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())

    def test_no_places_matching_selected_category_does_not_call_ai(self):
        self.place.category_code = 'CULTURE'
        self.place.save(update_fields=['category_code'])
        with patch('assistant.proposals.request_reply') as provider:
            response = self.client.post(self.url, {'request_type': 'GENERATE', 'expected_plan_version': 1,
                'constraints': {'preferred_categories': ['FOOD']}}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['candidates'], [])
        provider.assert_not_called()

    def test_model_empty_candidates_remain_a_normal_empty_draft(self):
        with patch('assistant.proposals.request_reply', return_value='{"candidates":[]}') as provider:
            response = self.client.post(self.url, {'request_type': 'GENERATE', 'expected_plan_version': 1}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['status'], 'REJECTED')
        self.assertEqual(response.data['candidates'], [])
        provider.assert_called_once()

    def test_editable_existing_items_can_be_replanned_without_new_places(self):
        self.place.is_active = False
        self.place.save(update_fields=['is_active'])
        self.itinerary()
        with patch('assistant.proposals.request_reply', return_value=json.dumps({'candidates': [{'changes': [
            {'action': 'MOVE', 'ref': 'I1', 'day_index': 1, 'sort_order': 1, 'start': '09:00', 'end': '10:00'}
        ]}]})) as provider:
            response = self.client.post(self.url, {'request_type': 'REPLAN', 'expected_plan_version': 1}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        provider.assert_called_once()
        self.assertTrue(response.data['candidates'])

    def test_invalid_ai_order_is_still_a_format_error_not_an_empty_draft(self):
        with patch('assistant.proposals.request_reply', return_value=json.dumps({'candidates': [
            {'changes': [self.add(sort_order=0)]}
        ]})):
            response = self.client.post(self.url, {'request_type': 'GENERATE', 'expected_plan_version': 1}, format='json')
        self.assertEqual(response.status_code, 502)
        self.assertFalse(AIProposal.objects.filter(trip_id=self.tid).exists())

    def test_generation_projects_place_ref_and_preserves_original_trip(self):
        self.itinerary()
        with patch("assistant.proposals.request_reply", return_value=json.dumps({"candidates": [
            {"changes": [self.add()]}, {"changes": [self.add()]},
        ]})) as provider:
            response = self.client.post(self.url, {"request_type": "REPLAN", "expected_plan_version": 1}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "VALIDATED")
        candidate = response.data["candidates"][0]
        self.assertEqual(len(response.data["candidates"]), 1)
        self.assertEqual(candidate["changes"][0]["destination_id"], self.place.pk)
        sent = json.loads(provider.call_args.args[0][1]["content"])
        self.assertEqual(sent["places"][0]["ref"], "D1")
        self.assertNotIn(self.place.name, str(sent))
        self.assertNotIn(self.place.external_id, str(sent))
        self.assertNotIn("비공개 메모", str(sent))
        self.assertTrue(provider.call_args.kwargs["json_output"])
        proposal = AIProposal.objects.get()
        self.assertEqual(proposal.base_plan_version, 1)
        self.assertAlmostEqual((proposal.expires_at - proposal.created_at).total_seconds(), 1800, delta=1)
        self.assertEqual(Itinerary.objects.filter(trip_id=self.tid).count(), 1)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_rejects_unknown_locations_and_fixed_changes_and_flags_hard_budget(self):
        self.itinerary(is_fixed=True)
        response = self.propose([
            {"changes": [self.add(ref="D99")]},
            {"changes": [{"action": "REMOVE", "ref": "I1"}]},
            {"changes": [self.add()]},
        ], constraints={"budget": "0"})
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "REJECTED")
        self.assertEqual([row["issues"][0] for row in response.data["candidates"]],
                         ["UNKNOWN_REFERENCE", "ITINERARY_PROTECTED", "BUDGET_UNVERIFIED"])

    def test_invalid_time_and_missing_required_destination_are_not_selectable(self):
        required = Destination.objects.create(provider="TOURAPI", external_id="other", city=self.seoul, name="필수 장소")
        response = self.propose([
            {"changes": [self.add(start="12:00", end="10:00")]},
            {"changes": [self.add(ref="D2")]},
        ], constraints={"required_destination_ids": [required.pk]})
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn("INVALID_ITINERARY_TIME_OR_LOCATION", response.data["candidates"][0]["issues"])
        self.assertIn("REQUIRED_DESTINATION_MISSING", response.data["candidates"][1]["issues"])

    def test_missing_schema_and_concurrent_trip_change_do_not_save_proposal(self):
        payload = {"request_type": "GENERATE", "expected_plan_version": 1}
        with patch("assistant.proposals.request_reply", return_value='{"candidates": "invalid"}'):
            self.assertEqual(self.client.post(self.url, payload, format="json").status_code, 502)

        def concurrent(*args, **kwargs):
            Trip.objects.filter(pk=self.tid).update(plan_version=2)
            return '{"candidates":[]}'

        with patch("assistant.proposals.request_reply", side_effect=concurrent):
            self.assertEqual(self.client.post(self.url, payload, format="json").status_code, 409)
        self.assertFalse(AIProposal.objects.exists())

    def test_list_detail_ownership_and_expiry(self):
        response = self.propose()
        self.assertEqual(response.status_code, 201, response.data)
        proposal = AIProposal.objects.get()
        proposal.expires_at = timezone.now() - timedelta(seconds=1)
        proposal.save(update_fields=["expires_at"])
        url = reverse("ai-proposal-detail", args=[self.tid, proposal.pk])
        self.assertEqual(self.client.get(url).data["status"], "EXPIRED")
        self.assertEqual(self.client.get(self.url).data["count"], 1)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 404)


class ProposalApprovalTests(ProposalApiTestCase):
    def decision_url(self, action, proposal_id):
        return reverse(f"ai-proposal-{action}", args=[self.tid, proposal_id])

    def approve(self, proposal_id, key="1", version=1):
        return self.client.post(self.decision_url("approval", proposal_id), {
            "selected_key": key, "expected_plan_version": version,
        }, format="json")

    def proposal_id(self, alternatives=None, **options):
        proposed = self.propose(alternatives, **options)
        self.assertEqual(proposed.status_code, 201, proposed.data)
        return proposed.data["id"]

    def test_approval_is_atomic_idempotent_and_keeps_fixed_items(self):
        fixed = self.itinerary(is_fixed=True)
        proposal_id = self.proposal_id([
            {"changes": [self.add()]}, {"changes": [self.add(sort_order=3)]},
        ])
        response = self.approve(proposal_id)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "APPROVED")
        self.assertEqual(response.data["plan_version"], 2)
        self.assertEqual(response.data["before_snapshot"], {"items": []})
        row = response.data["after_snapshot"]["items"][0]
        self.assertEqual(row["destination_id"], self.place.pk)
        self.assertEqual(Itinerary.objects.get(pk=fixed.pk).private_note, "비공개 메모")
        repeated = self.approve(proposal_id)
        self.assertEqual(repeated.status_code, 200, repeated.data)
        self.assertEqual(repeated.json(), response.json())
        self.assertEqual(self.approve(proposal_id, key="2").status_code, 409)
        self.assertEqual(Itinerary.objects.filter(trip_id=self.tid).count(), 2)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)

    def test_stale_and_expired_and_cancelled_proposals_leave_trip_untouched(self):
        stale_id, expiring_id, cancel_id = (self.proposal_id() for _ in range(3))
        AIProposal.objects.filter(pk=expiring_id).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.approve(expiring_id).status_code, 409)
        cancel_url = self.decision_url("cancellation", cancel_id)
        for _ in range(2):
            response = self.client.post(cancel_url, {}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data["status"], "CANCELLED")
        self.assertEqual(self.approve(cancel_id).status_code, 409)
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        updated = self.client.patch(self.trip_url(self.trip), {"party_size": 2, "expected_plan_version": 1},
                                    format="json")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(self.approve(stale_id).status_code, 409)
        self.assertEqual(self.approve(stale_id, version=2).status_code, 409)
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)

    def test_conflict_during_write_rolls_back_insert_and_plan_version(self):
        proposal_id = self.proposal_id()
        with patch("assistant.approval.invalidate_segments", side_effect=PlanConflict):
            response = self.approve(proposal_id)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        self.assertEqual(AIProposal.objects.get(pk=proposal_id).status, "VALIDATED")

    def test_changed_catalog_and_other_user_are_checked_before_apply(self):
        proposal_id = self.proposal_id()
        self.client.force_login(self.other)
        self.assertEqual(self.approve(proposal_id).status_code, 404)
        self.assertEqual(self.client.post(self.decision_url("cancellation", proposal_id), {}, format="json").status_code,
                         404)
        self.client.force_login(self.user)
        Destination.objects.filter(pk=self.place.pk).update(is_active=False)
        self.assertEqual(self.approve(proposal_id).status_code, 409)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_swapping_slots_keeps_itinerary_identity_and_removes_old_route(self):
        first = self.itinerary(sort_order=1)
        second = self.itinerary(sort_order=2)
        self.itinerary(sort_order=3, is_fixed=True)
        route = RouteSegment.objects.create(from_itinerary=first, to_itinerary=second, provider="TAGO",
                                            mode="RAIL", party_size_snapshot=1)
        proposal_id = self.proposal_id([{"changes": [
            {"action": "MOVE", "ref": "I1", "day_index": 1, "sort_order": 2, "start": "11:00", "end": "12:00"},
            {"action": "MOVE", "ref": "I2", "day_index": 1, "sort_order": 1, "start": "09:00", "end": "10:00"},
        ]}], request_type="REPLAN")
        response = self.approve(proposal_id)
        self.assertEqual(response.status_code, 200, response.data)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((first.sort_order, second.sort_order), (2, 1))
        self.assertEqual(first.private_note, "비공개 메모")
        self.assertFalse(RouteSegment.objects.filter(pk=route.pk).exists())
        self.assertTrue(Trip.objects.get(pk=self.tid).routes_need_recalculation)

    def test_moving_time_stales_only_affected_segment(self):
        first = self.itinerary(sort_order=1)
        middle = self.itinerary(sort_order=2)
        third = self.itinerary(sort_order=3)
        changed = RouteSegment.objects.create(from_itinerary=first, to_itinerary=middle, provider="TAGO",
                                              mode="RAIL", party_size_snapshot=1, status="VALID")
        untouched = RouteSegment.objects.create(from_itinerary=middle, to_itinerary=third, provider="TAGO",
                                                mode="RAIL", party_size_snapshot=1, status="VALID")
        proposal_id = self.proposal_id([{"changes": [
            {"action": "MOVE", "ref": "I1", "day_index": 1, "sort_order": 1, "start": "09:00", "end": "10:00"},
        ]}], request_type="REPLAN")
        response = self.approve(proposal_id)
        self.assertEqual(response.status_code, 200, response.data)
        changed.refresh_from_db()
        untouched.refresh_from_db()
        self.assertEqual((changed.status, untouched.status), ("STALE", "VALID"))
        self.assertEqual(
            self.client.post(self.decision_url("cancellation", proposal_id), {}, format="json").status_code, 409,
        )

    def test_approved_move_refreshes_only_the_affected_saved_route(self):
        first = self.itinerary(sort_order=1, start_at=NOW - timedelta(hours=1), end_at=NOW)
        middle = self.itinerary(sort_order=2)
        third = self.itinerary(sort_order=3, is_fixed=True)
        search_url = reverse("trip-route-search", args=[self.tid])
        selection_url = reverse("trip-route-selection", args=[self.tid])
        list_url = reverse("trip-route-list", args=[self.tid])
        summary_url = reverse("trip-route-summary", args=[self.tid])

        def search(start, end, version, **times):
            body = {
                "from_itinerary_id": start.pk, "to_itinerary_id": end.pk, "expected_plan_version": version,
                "query": {
                    "origin": {"name": "출발역", "location_type": "STATION", "provider": "TAGO",
                               "external_id": str(start.pk)},
                    "destination": {"name": "도착역", "location_type": "STATION", "provider": "TAGO",
                                    "external_id": str(end.pk)},
                    "allowed_modes": ["RAIL"], **times,
                },
            }
            response = self.client.post(search_url, body, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data["plan_version"], version)
            return {**body, "option_id": response.data["options"][0]["option_id"]}

        def save(selection, version):
            response = self.client.put(selection_url, selection, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data["plan_version"], version)
            return response.data

        def fetch(_, query):
            fare = 0
            if query.origin.external_id == str(first.pk):
                fare = 100 if query.departure_at == NOW else 250
            return successful([route_option(query, "train", mode="RAIL", fare=fare)])

        adapter = transport_stub({})
        adapter.search.side_effect = fetch
        with patch("transport.search.DomesticTransport", return_value=adapter):
            affected = save(search(first, middle, 1), 2)
            unaffected = save(search(middle, third, 2, departure_at=NOW.isoformat()), 3)
            old_selection = search(first, middle, 3)
            before = self.client.get(summary_url).data
            self.assertEqual((before["stale_count"], before["cost"]["known_count"], before["cost"]["subtotal"]),
                             (0, 2, "100.0000"))

            proposal_id = self.proposal_id([{"changes": [
                {"action": "MOVE", "ref": "I1", "day_index": 1, "sort_order": 1, "start": "09:00", "end": "10:00"},
            ]}], request_type="REPLAN", expected_plan_version=3)
            approved = self.approve(proposal_id, version=3)
            self.assertEqual(approved.status_code, 200, approved.data)
            self.assertEqual(approved.data["plan_version"], 4)
            self.assertTrue(self.client.get(self.trip_url(self.trip)).data["routes_need_recalculation"])

            routes = self.client.get(list_url).data["results"]
            self.assertEqual([(row["id"], row["status"]) for row in routes],
                             [(affected["id"], "STALE"), (unaffected["id"], "VALID")])
            summary = self.client.get(summary_url).data
            self.assertEqual((summary["stale_count"], summary["missing_count"]), (1, 0))
            self.assertEqual((summary["cost"]["known_count"], summary["cost"]["unknown_count"],
                              summary["cost"]["subtotal"]), (1, 1, "0.0000"))

            self.assertEqual(self.client.put(selection_url, old_selection, format="json").status_code, 409)
            reused = self.client.put(selection_url, {**old_selection, "expected_plan_version": 4}, format="json")
            self.assertEqual(reused.status_code, 409)
            refreshed = save(search(first, middle, 4), 5)

        self.assertEqual((refreshed["id"], refreshed["status"], refreshed["amount"]),
                         (affected["id"], "VALID", "250.0000"))
        self.assertEqual(adapter.search.call_args.args[1].departure_at, NOW + timedelta(hours=1))
        after = self.client.get(summary_url).data
        self.assertEqual((after["plan_version"], after["stale_count"], after["missing_count"]), (5, 0, 0))
        self.assertEqual((after["cost"]["known_count"], after["cost"]["subtotal"]), (2, "250.0000"))
        self.assertFalse(self.client.get(self.trip_url(self.trip)).data["routes_need_recalculation"])
        saved_routes = self.client.get(list_url).data["results"]
        self.assertEqual(saved_routes[1], {key: value for key, value in unaffected.items() if key != "plan_version"})
        history = self.client.get(reverse("replan-history", args=[self.tid])).data["results"]
        self.assertEqual([(row["id"], row["base_plan_version"], row["applied_plan_version"]) for row in history],
                         [(proposal_id, 3, 4)])

    def test_approval_arriving_during_another_approval_replays_same_result(self):
        proposal_id = self.proposal_id()

        def first_writer_wins(trip, version, **kwargs):
            with patch("assistant.approval.change_plan", change_plan):
                approve_proposal(trip, AIProposal.objects.get(pk=proposal_id), "1", version)
            return change_plan(trip, version, **kwargs)

        with patch("assistant.approval.change_plan", side_effect=first_writer_wins):
            response = self.approve(proposal_id)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["plan_version"], 2)
        self.assertEqual(Itinerary.objects.filter(trip_id=self.tid).count(), 1)

    def test_creation_and_approval_require_csrf(self):
        browser = APIClient(enforce_csrf_checks=True)
        payload = {"request_type": "GENERATE", "expected_plan_version": 1}
        self.assertEqual(browser.post(self.url, payload, format="json").status_code, 401)
        browser.force_login(self.user)
        self.assertEqual(browser.post(self.url, payload, format="json").status_code, 403)
        proposal_id = self.proposal_id()
        approve = self.decision_url("approval", proposal_id)
        approval = {"selected_key": "1", "expected_plan_version": 1}
        self.assertEqual(browser.post(approve, approval, format="json").status_code, 403)
        token = browser.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
        response = browser.post(approve, approval, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200, response.data)

    def test_expired_login_cannot_read_or_approve_an_existing_proposal(self):
        proposal_id = self.proposal_id()
        browser = APIClient(enforce_csrf_checks=True)
        browser.force_login(self.user)
        token = browser.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
        session_key = browser.cookies[settings.SESSION_COOKIE_NAME].value
        Session.objects.filter(session_key=session_key).update(expire_date=timezone.now() - timedelta(seconds=1))

        approval = self.decision_url("approval", proposal_id)
        response = browser.post(approval, {"selected_key": "1", "expected_plan_version": 1},
                                format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(browser.get(reverse("replan-history", args=[self.tid])).status_code, 401)
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)


class ProposalHistoryTests(ProposalApiTestCase):
    def test_history_is_paginated_owner_only_and_contains_only_approved_changes(self):
        pending = self.propose().data["id"]
        cancel_id = self.propose().data["id"]
        cancel_url = reverse("ai-proposal-cancellation", args=[self.tid, cancel_id])
        self.assertEqual(self.client.post(cancel_url, {}, format="json").status_code, 200)
        approved_ids = []
        for version in (1, 2):
            addition = self.add(day_index=version)
            proposal = self.propose([{"changes": [addition]}], expected_plan_version=version, request_reason="일정 추가",
                                    constraints={'required_destination_ids': [self.place.pk]})
            self.assertEqual(proposal.status_code, 201, proposal.data)
            pid = proposal.data["id"]
            approval = reverse("ai-proposal-approval", args=[self.tid, pid])
            response = self.client.post(approval, {"selected_key": "1", "expected_plan_version": version}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            approved_ids.append(pid)
        url = reverse("replan-history", args=[self.tid])
        result = self.client.get(url, {"page_size": 1})
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result["Cache-Control"])
        self.assertEqual(result.data["count"], 2)
        first = result.data["results"][0]
        self.assertEqual(first["id"], approved_ids[1])
        self.assertEqual(first["base_plan_version"], 2)
        self.assertEqual(first["applied_plan_version"], 3)
        self.assertEqual(first["after_snapshot"]["items"][0]["day_index"], 2)
        back = self.client.get(url, {"page": 2, "page_size": 1}).data["results"][0]
        self.assertEqual(back["id"], approved_ids[0])
        self.assertNotIn(pending, approved_ids)
        self.assertNotIn(cancel_id, approved_ids)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_personalizing_a_published_copy_keeps_source_and_history_separate(self):
        source = self.itinerary(day_index=2, end_day_index=2)
        published = self.client.post("/api/v1/courses/", {
            "trip_id": self.tid, "title": "공개 일정", "body": "코스 소개",
        }, format="json")
        self.assertEqual(published.status_code, 201, published.data)
        self.client.force_login(self.other)
        copied = self.client.post(f"/api/v1/courses/{published.data['id']}/copies/", {
            "copy_request_key": str(uuid4()), "start_date": "2027-01-08",
        }, format="json")
        self.assertEqual(copied.status_code, 201, copied.data)
        copy_id = copied.data["id"]
        copied_list = reverse("ai-proposal-list", args=[copy_id])
        with patch("assistant.proposals.request_reply", return_value=json.dumps({"candidates": [
            {"changes": [self.add()]},
        ]})):
            proposed = self.client.post(copied_list, {"request_type": "PERSONALIZE",
                                                      "expected_plan_version": 1}, format="json")
        self.assertEqual(proposed.status_code, 201, proposed.data)
        response = self.client.post(reverse("ai-proposal-approval", args=[copy_id, proposed.data["id"]]), {
            "selected_key": "1", "expected_plan_version": 1,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.client.get(reverse("replan-history", args=[copy_id])).data["count"], 1)
        self.assertEqual(Itinerary.objects.filter(trip_id=copy_id).count(), 2)
        self.assertEqual(list(Itinerary.objects.filter(trip_id=self.tid).values_list("pk", flat=True)), [source.pk])
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
