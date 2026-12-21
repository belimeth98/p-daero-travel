import json
from datetime import datetime, timezone as utc
from unittest.mock import patch

from django.conf import settings
from django.db.models import F
from django.urls import reverse
from rest_framework.test import APIClient

from assistant.models import AIProposal, TripGuide
from assistant.proposal_schema import Constraints
from assistant.proposals import evaluate_candidate
from destinations.models import Destination
from trips.models import Itinerary, Trip

from .test_trips import TripApiTestCase


class TripGuideTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip()
        self.tid = self.trip["id"]
        self.url = reverse("trip-guide", args=[self.tid])
        self.place = Destination.objects.create(provider="TOURAPI", external_id="synthetic-guide-place",
                                                city=self.seoul, name="합성 문화시설", category_code="CULTURE")

    def save(self, revision=0, **changes):
        data = {"expected_revision": revision, "purpose": "GENERATE", "step": 0, "answers": {},
                "skipped_steps": [], "paused": False, "finished": False, **changes}
        return self.client.patch(self.url, data, format="json")

    def generate(self, **changes):
        return self.client.post(reverse("trip-guide-proposal", args=[self.tid]),
                                {"expected_revision": 1, "expected_plan_version": 1, **changes}, format="json")

    def output(self, changes=None):
        return json.dumps({"candidates": [{"changes": changes or [{"action": "ADD", "ref": "D1", "day_index": 1,
                                                                  "sort_order": 1, "start": "10:00", "end": "11:00"}]}]})

    def test_get_does_not_create_state_and_skipping_resumes_without_changing_plan(self):
        initial = self.client.get(self.url)
        self.assertEqual(initial.status_code, 200)
        self.assertEqual(initial.data["revision"], 0)
        self.assertFalse(TripGuide.objects.exists())
        saved = self.save(step=3, skipped_steps=[0, 1, 2], paused=True)
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["revision"], 1)
        resumed = self.client.get(self.url).data
        self.assertEqual((resumed["step"], resumed["paused"], resumed["skipped_steps"]), (3, True, [0, 1, 2]))
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        self.assertFalse(Itinerary.objects.exists())

    def test_guide_conflict_and_bad_payload_leave_answers_unchanged(self):
        self.assertEqual(self.save(answers={"pace": "RELAXED"}).status_code, 200)
        self.assertEqual(self.save(answers={"pace": "ACTIVE"}).status_code, 409)
        for changes in ({"step": 4}, {"answers": {"pace": "OTHER"}}, {"answers": {"owner_id": self.other.pk}},
                        {"user_id": self.other.pk}, {"answers": {"delay_minutes": True}}):
            with self.subTest(changes=changes):
                self.assertEqual(self.save(revision=1, **changes).status_code, 400)
        self.assertEqual(TripGuide.objects.get().answers["pace"], "RELAXED")
        self.assertEqual(TripGuide.objects.get().revision, 1)

    def test_places_and_selected_ids_are_scoped_to_trip_city(self):
        foreign = Destination.objects.create(provider="WIKIDATA", external_id="Q1234", city=self.tokyo,
                                             name="다른 도시 합성 장소", category_code="CULTURE")
        result = self.client.get(reverse("trip-guide-places", args=[self.tid]), {"category": "CULTURE"})
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual([place["id"] for place in result.data["results"]], [self.place.pk])
        self.assertEqual(self.save(answers={"required_destination_ids": [foreign.pk]}).status_code, 400)
        self.assertFalse(TripGuide.objects.exists())

    def test_all_guide_endpoints_require_owner_and_csrf(self):
        self.client.force_login(self.other)
        for name in ("trip-guide", "trip-guide-places", "trip-guide-recommendations", "trip-guide-proposal", "trip-guide-place-search"):
            url = reverse(name, args=[self.tid])
            result = self.client.get(url) if name in {"trip-guide", "trip-guide-places"} else self.client.post(url, {}, format="json")
            self.assertEqual(result.status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 401)
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.patch(self.url, {}, format="json").status_code, 403)
        for name in ("trip-guide-recommendations", "trip-guide-proposal", "trip-guide-place-search"):
            self.assertEqual(client.post(reverse(name, args=[self.tid]), {}, format="json").status_code, 403)

    def test_expired_selected_place_does_not_trap_user_in_guide_step(self):
        self.assertEqual(self.save(step=3, answers={"required_destination_ids": [self.place.pk]}).status_code, 200)
        self.place.is_active = False
        self.place.save(update_fields=["is_active"])
        back = self.save(revision=1, step=2, answers={"required_destination_ids": [self.place.pk]})
        self.assertEqual(back.status_code, 200, back.data)
        self.assertEqual(self.save(revision=2, step=2, answers={"required_destination_ids": []}).status_code, 200)
        self.assertEqual(TripGuide.objects.get().answers["required_destination_ids"], [])

    @patch("assistant.guide.request_reply")
    def test_llm_suggests_typed_preferences_without_exporting_places_or_saving_answers(self, provider):
        provider.return_value = json.dumps({"options": [{"pace": "RELAXED", "category": "CULTURE", "reason": "쉬는 시간을 넉넉히 둘 수 있어요."}]})
        url = reverse("trip-guide-recommendations", args=[self.tid])
        result = self.client.post(url, {"expected_revision": 0, "note": "쉬고 싶어요"}, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        sent = str(provider.call_args)
        self.assertNotIn(self.place.name, sent)
        self.assertNotIn(self.place.external_id, sent)
        self.assertNotIn("latitude", sent)
        self.assertFalse(TripGuide.objects.exists())
        self.assertFalse(Itinerary.objects.exists())
        provider.return_value = '{"options":[{"pace":"UNKNOWN"}]}'
        self.assertEqual(self.client.post(url, {"expected_revision": 0}, format="json").status_code, 502)
        self.assertFalse(TripGuide.objects.exists())

    @patch("assistant.guide.request_reply")
    def test_suggestion_arriving_after_answer_change_is_rejected(self, provider):
        def reply(*args, **kwargs):
            self.save(answers={"pace": "ACTIVE"})
            return '{"options":[{"pace":"RELAXED","category":"CULTURE","reason":"test"}]}'
        provider.side_effect = reply
        response = self.client.post(reverse("trip-guide-recommendations", args=[self.tid]), {"expected_revision": 0}, format="json")
        self.assertEqual(response.status_code, 409)

    @patch("assistant.proposals.request_reply")
    def test_guide_generates_then_requires_explicit_approval_and_keeps_progress_after_reload(self, provider):
        self.save(step=3, answers={"pace": "RELAXED", "category": "CULTURE", "required_destination_ids": [self.place.pk]})
        provider.return_value = self.output()
        response = self.generate()
        self.assertEqual(response.status_code, 201, response.data)
        proposal = response.data["proposal"]
        self.assertEqual(proposal["status"], "VALIDATED")
        self.assertEqual(proposal["constraints"]["pace"], "RELAXED")
        self.assertEqual(response.data["guide"]["revision"], 2)
        self.assertEqual(self.client.get(self.url).data["last_proposal_id"], proposal["id"])
        self.assertFalse(Itinerary.objects.exists())
        result = self.client.post(reverse("ai-proposal-approval", args=[self.tid, proposal["id"]]),
                                  {"expected_plan_version": 1, "selected_key": "1"}, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(Itinerary.objects.count(), 1)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)
        self.assertEqual(TripGuide.objects.get().revision, 2)

    @patch("assistant.proposals.request_reply")
    def test_concurrent_guide_edit_rolls_back_generated_proposal(self, provider):
        self.save(step=3)
        def reply(*args, **kwargs):
            TripGuide.objects.filter(trip_id=self.tid).update(revision=F("revision") + 1)
            return self.output()
        provider.side_effect = reply
        self.assertEqual(self.generate().status_code, 409)
        self.assertFalse(AIProposal.objects.exists())
        self.assertFalse(Itinerary.objects.exists())

    def test_generation_requires_last_step_and_latest_plan_version(self):
        self.save()
        self.assertEqual(self.generate().status_code, 400)
        self.save(revision=1, step=3)
        self.assertEqual(self.generate(expected_revision=2, expected_plan_version=99).status_code, 409)
        self.assertFalse(AIProposal.objects.exists())

    @patch("assistant.proposals.request_reply")
    def test_hard_budget_still_blocks_unverified_cost(self, provider):
        self.save(step=3)
        Trip.objects.filter(pk=self.tid).update(budget="10000", budget_is_hard_limit=True)
        provider.return_value = self.output()
        response = self.generate()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertFalse(response.data["proposal"]["candidates"][0]["selectable"])
        self.assertIn("BUDGET_UNVERIFIED", response.data["proposal"]["candidates"][0]["issues"])

    def test_replan_protects_past_and_unknown_time_and_rejects_earlier_additions(self):
        trip = Trip.objects.get(pk=self.tid)
        item = Itinerary.objects.create(trip=trip, city=self.seoul, title="이전 일정", day_index=1,
                                        end_day_index=1, sort_order=1, start_timezone="Asia/Seoul", end_timezone="Asia/Seoul",
                                        start_at=datetime(2027, 1, 5, 0, tzinfo=utc.utc),
                                        end_at=datetime(2027, 1, 5, 1, tzinfo=utc.utc))
        constraints = Constraints(not_before=datetime(2027, 1, 5, 2, tzinfo=utc.utc))
        candidate = evaluate_candidate(trip, constraints, [{"action": "MOVE", "itinerary_id": item.pk,
                                                          "day_index": 1, "sort_order": 1, "start": "12:00", "end": "13:00"}])
        self.assertIn("ITINERARY_PROTECTED", candidate.issues)
        added = evaluate_candidate(trip, constraints, [{"action": "ADD", "destination_id": self.place.pk,
                                                      "day_index": 1, "sort_order": 2, "start": "10:00", "end": "10:30"}])
        self.assertIn("BEFORE_ALLOWED_TIME", added.issues)

    def test_pace_limit_is_enforced_on_server(self):
        changes = [{"action": "ADD", "destination_id": self.place.pk, "day_index": 1, "sort_order": i + 1,
                    "start": f"{9 + i:02}:00", "end": f"{9 + i:02}:30"} for i in range(4)]
        result = evaluate_candidate(Trip.objects.get(pk=self.tid), Constraints(pace="RELAXED"), changes)
        self.assertIn("PACE_LIMIT_EXCEEDED", result.issues)

    def test_pause_finish_and_restart_do_not_modify_the_plan(self):
        saved = self.save(step=3, finished=True, answers={"note": "API_KEY=synthetic-secret-12345"})
        self.assertEqual(saved.status_code, 200)
        self.assertNotIn("synthetic-secret", TripGuide.objects.get().answers["note"])
        self.assertEqual(self.save(revision=1, step=0).status_code, 200)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        self.assertFalse(Itinerary.objects.exists())

    @patch("assistant.guide.request_reply")
    def test_place_step_recommends_actual_places_without_changing_confirmed_style(self, provider):
        self.save(step=1, answers={"pace": "ACTIVE", "category": "CULTURE"})
        provider.return_value = json.dumps({"categories": [{"category": "CULTURE", "reason": "관심 있는 전시를 둘러볼 수 있어요."}]})
        result = self.client.post(reverse("trip-guide-recommendations", args=[self.tid]),
                                  {"expected_revision": 1}, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["kind"], "places")
        self.assertEqual(result.data["places"][0]["id"], self.place.pk)
        self.assertNotIn("options", result.data)
        self.assertEqual(TripGuide.objects.get().answers["pace"], "ACTIVE")
        self.assertNotIn(self.place.name, str(provider.call_args))
        self.assertNotIn("Offer one to three different travel preference choices", str(provider.call_args))

    @patch("assistant.guide.request_reply")
    def test_unrelated_steps_reject_recommendations_without_llm_call(self, provider):
        for revision, step in enumerate((2, 3)):
            self.save(revision=revision, step=step)
            result = self.client.post(reverse("trip-guide-recommendations", args=[self.tid]),
                                      {"expected_revision": revision + 1}, format="json")
            self.assertEqual(result.status_code, 400)
        provider.assert_not_called()

    @patch("assistant.guide_places.KakaoLocalAdapter.fetch")
    def test_place_search_uses_db_first_ignores_category_and_never_exports_catalog(self, provider):
        self.save(step=1, answers={"category": "FOOD"})
        url = reverse("trip-guide-place-search", args=[self.tid])
        result = self.client.post(url, {"expected_revision": 1, "query": "합성 문화"}, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["source"], "DB")
        self.assertEqual(result.data["results"][0]["id"], self.place.pk)
        provider.assert_not_called()
        rows = self.client.get(reverse("trip-guide-places", args=[self.tid]), {"q": "합성 문화", "category": "FOOD"})
        self.assertEqual(rows.data["results"][0]["id"], self.place.pk)

    def test_manual_candidates_are_scoped_capped_and_keep_unverified_origin(self):
        place = {"name": "합성 후보", "city_id": self.tokyo.pk, "source": "LLM_UNVERIFIED"}
        self.assertEqual(self.save(answers={"manual_places": [place]}).status_code, 400)
        place["city_id"] = self.seoul.pk
        self.assertEqual(self.save(answers={"manual_places": [{**place, "source": "DB"}]}).status_code, 400)
        rows = [{**place, "name": f"합성 후보 {index}"} for index in range(12)]
        self.assertEqual(self.save(answers={"manual_places": rows, "required_destination_ids": [self.place.pk]}).status_code, 400)
        saved = self.save(answers={"manual_places": [place, place]})
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["answers"]["manual_places"], [{**place, "day_index": None, "meal": None}])

    @patch("assistant.proposals.request_reply")
    def test_selected_model_place_flows_through_proposal_and_approval_as_unverified_itinerary(self, provider):
        manual = {"name": "합성 미확인 전시관", "city_id": self.seoul.pk, "source": "LLM_UNVERIFIED"}
        self.save(step=3, answers={"manual_places": [manual]})
        provider.return_value = self.output([{"action": "ADD", "ref": "M1", "day_index": 1,
                                             "sort_order": 1, "start": "10:00", "end": "11:00"}])
        response = self.generate()
        self.assertEqual(response.status_code, 201, response.data)
        proposal = response.data["proposal"]
        self.assertTrue(proposal["candidates"][0]["selectable"], proposal)
        self.assertIn("UNVERIFIED_PLACE", proposal["candidates"][0]["warnings"])
        self.assertNotIn(manual["name"], str(provider.call_args))
        self.assertFalse(Itinerary.objects.exists())
        approved = self.client.post(reverse("ai-proposal-approval", args=[self.tid, proposal["id"]]),
                                    {"expected_plan_version": 1, "selected_key": "1"}, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        item = Itinerary.objects.get()
        self.assertEqual(item.title, manual["name"])
        self.assertIsNone(item.destination_id)
        self.assertIn("미확인", item.private_note)
        self.assertEqual(Destination.objects.count(), 1)

    def test_missing_or_forged_manual_place_cannot_pass_validation(self):
        manual = {"name": "합성 후보", "city_id": self.seoul.pk, "source": "LLM_UNVERIFIED"}
        constraints = Constraints(manual_places=[manual])
        trip = Trip.objects.get(pk=self.tid)
        missing = evaluate_candidate(trip, constraints, [])
        self.assertIn("REQUIRED_MANUAL_PLACE_MISSING", missing.issues)
        invalid = evaluate_candidate(trip, constraints, [{"action": "ADD", "manual_place": {**manual, "city_id": self.tokyo.pk},
                                                         "day_index": 1, "sort_order": 1, "start": "10:00", "end": "11:00"}])
        self.assertIn("DESTINATION_UNAVAILABLE", invalid.issues)

    def test_preparation_completion_keeps_checklist_progress_and_plan_version_separate(self):
        saved = self.save(step=3, finished=True, answers={"checklist_done": False})
        self.assertFalse(saved.data["answers"]["checklist_done"])
        done = self.save(revision=1, step=3, finished=True, answers={"checklist_done": True})
        self.assertTrue(done.data["answers"]["checklist_done"])
        self.assertTrue(self.client.get(self.url).data["answers"]["checklist_done"])
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_step_migration_preserves_answers_and_invalidates_previous_revision(self):
        from importlib import import_module
        from types import SimpleNamespace
        from django.apps import apps
        from django.db import connection
        self.save(step=1, skipped_steps=[1], answers={"note": "합성 답변"})
        swap = import_module("assistant.migrations.0004_reorder_guide_steps").swap_steps
        swap(apps, SimpleNamespace(connection=connection))
        row = TripGuide.objects.get()
        self.assertEqual((row.step, row.skipped_steps, row.revision, row.answers["note"]), (2, [2], 2, "합성 답변"))
        swap(apps, SimpleNamespace(connection=connection))
        row.refresh_from_db()
        self.assertEqual((row.step, row.skipped_steps, row.revision), (1, [1], 3))
