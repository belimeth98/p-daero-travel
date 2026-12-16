import json
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone

from assistant.models import AIProposal
from destinations.models import Destination
from trips.models import Itinerary, Trip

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
