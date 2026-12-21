import json
from unittest.mock import Mock, patch

from django.urls import reverse
from rest_framework.test import APIClient

from assistant.models import AIProposal, ChatMessage, ChatSession
from common.enums import ErrorCode
from destinations.models import Destination
from integrations.adapters.domestic.common import AdapterFailure
from trips.models import Itinerary, Trip

from .test_trips import TripApiTestCase

HAEUNDAE = "합성 해운대 해변"


def consult_reply(reply="해운대 점심을 둘째 날에 넣을게요.", **conditions):
    body = {"pace": "RELAXED", "walk_less": True,
            "places": [{"query": "해운대", "day_index": 2, "meal": "LUNCH"}], "notes": ["여유로운 일정"]}
    body.update(conditions)
    return json.dumps({"reply": reply, "conditions": body}, ensure_ascii=False)


class TripConsultTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip(title="전달하지 않을 비공개 제목", duration_days=3, party_size=3)
        self.tid = self.trip["id"]
        self.place = Destination.objects.create(provider="TOURAPI", external_id="synthetic-consult-place",
                                                city=self.seoul, name=HAEUNDAE, category_code="LEISURE")
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid)
        self.provider = Mock()
        self.provider.reply.return_value = consult_reply()

    @staticmethod
    def sent(messages):
        return json.dumps(messages, ensure_ascii=False).replace('\\"', '"')

    def consult(self, content="부모님과 가요. 걷는 거리는 줄이고 둘째 날 해운대에서 점심 먹고 싶어요", session=None):
        url = reverse("ai-consult-message", args=[(session or self.session).pk])
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider):
            return self.client.post(url, {"content": content}, format="json")

    def conditions_url(self, session=None):
        return reverse("ai-consult-conditions", args=[(session or self.session).pk])

    def draft(self, **changes):
        self.session.refresh_from_db()
        data = {"expected_revision": self.session.conditions_revision, "expected_plan_version": 1, **changes}
        return self.client.post(reverse("ai-consult-draft", args=[self.session.pk]), data, format="json")

    def proposal_output(self, day=2):
        return json.dumps({"candidates": [{"changes": [
            {"action": "ADD", "ref": "D1", "day_index": day, "sort_order": 1, "start": "12:00", "end": "13:00"}]}]})

    # --- 상담 재개와 접근 제어 ---------------------------------------------------------------

    def test_sessions_are_filtered_by_owned_trip_and_resume_after_reload(self):
        other_trip = self.create_trip(title="다른 여행")
        ChatSession.objects.create(user=self.user, trip_id=other_trip["id"])
        ChatSession.objects.create(user=self.user)
        result = self.client.get(reverse("ai-session-list"), {"trip": self.tid})
        self.assertEqual(result.status_code, 200)
        self.assertEqual([row["id"] for row in result.data["results"]], [self.session.pk])
        self.assertEqual(self.consult().status_code, 201)
        # A reload reads the same session, messages and confirmed conditions again.
        again = self.client.get(reverse("ai-session-list"), {"trip": self.tid}).data["results"][0]
        self.assertEqual(again["id"], self.session.pk)
        messages = self.client.get(reverse("ai-session-messages", args=[self.session.pk])).data["results"]
        self.assertEqual([m["role"] for m in messages], ["USER", "ASSISTANT"])
        self.assertEqual(self.client.get(self.conditions_url()).data["places"][0]["name"], HAEUNDAE)

    def test_other_users_trip_and_sessions_are_not_reachable(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("ai-session-list"), {"trip": self.tid}).status_code, 404)
        self.assertEqual(self.client.get(self.conditions_url()).status_code, 404)
        self.assertEqual(self.client.patch(self.conditions_url(), {"expected_revision": 0}, format="json").status_code, 404)
        self.assertEqual(self.consult().status_code, 404)
        self.assertEqual(self.draft().status_code, 404)
        self.assertEqual(self.client.get(reverse("ai-session-list"), {"trip": "abc"}).status_code, 404)

    def test_session_without_a_trip_is_not_a_consultation(self):
        plain = ChatSession.objects.create(user=self.user)
        self.assertEqual(self.client.get(self.conditions_url(plain)).status_code, 404)
        self.assertEqual(self.consult(session=plain).status_code, 404)

    def test_new_endpoints_require_csrf_and_login(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        for name, method in (("ai-consult-message", "post"), ("ai-consult-conditions", "patch"),
                             ("ai-consult-draft", "post")):
            self.assertEqual(getattr(client, method)(reverse(name, args=[self.session.pk]), {}, format="json").status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.conditions_url()).status_code, 401)

    # --- 상담과 조건 -------------------------------------------------------------------------

    def test_consult_saves_turn_and_confirmed_conditions_without_leaking_trip_or_catalog_data(self):
        result = self.consult()
        self.assertEqual(result.status_code, 201, result.data)
        conditions = result.data["conditions"]
        self.assertEqual((conditions["pace"], conditions["walk_less"], conditions["revision"]), ("RELAXED", True, 1))
        place = conditions["places"][0]
        self.assertEqual((place["query"], place["destination_id"], place["day_index"], place["meal"]),
                         ("해운대", self.place.pk, 2, "LUNCH"))
        sent = self.sent(self.provider.reply.call_args.args[0])
        self.assertIn('"duration_days": 3', sent)
        self.assertIn('"party_size": 3', sent)
        self.assertIn("서울", sent)
        self.assertNotIn("전달하지 않을 비공개 제목", sent)
        self.assertNotIn(HAEUNDAE, sent)
        self.assertNotIn("synthetic-consult-place", sent)
        self.assertEqual(self.provider.reply.call_args.kwargs["json_output"], True)
        self.assertEqual(Itinerary.objects.count(), 0)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_followup_changes_condition_and_previous_values_are_sent_back(self):
        self.consult()
        self.provider.reply.return_value = consult_reply(
            "해운대를 첫날로 바꿨어요.", places=[{"query": "해운대", "day_index": 1, "meal": "LUNCH"}])
        result = self.consult("해운대는 첫날로 바꿔줘")
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["conditions"]["places"][0]["day_index"], 1)
        self.assertEqual(result.data["conditions"]["revision"], 2)
        sent = self.sent(self.provider.reply.call_args.args[0])
        self.assertIn('"day_index": 2', sent)  # current conditions were supplied for the edit
        self.assertEqual(ChatMessage.objects.filter(session=self.session).count(), 4)

    def test_out_of_range_day_and_unknown_place_are_kept_unresolved_not_invented(self):
        self.provider.reply.return_value = consult_reply(places=[
            {"query": "해운대", "day_index": 9, "meal": None}, {"query": "존재하지 않는 장소", "day_index": 1}])
        places = self.consult().data["conditions"]["places"]
        self.assertIsNone(places[0]["day_index"])
        self.assertIsNone(places[1]["destination_id"])
        self.assertIsNone(places[1]["name"])

    def test_invalid_or_oversized_model_output_saves_nothing(self):
        for raw in ("not json", json.dumps({"reply": "답", "conditions": {"pace": "FAST"}}),
                    json.dumps({"reply": "", "conditions": {}}), json.dumps({"reply": "답", "conditions": {}, "x": 1})):
            with self.subTest(raw=raw):
                self.provider.reply.return_value = raw
                self.assertEqual(self.consult().status_code, 502)
        self.assertFalse(ChatMessage.objects.exists())
        self.session.refresh_from_db()
        self.assertEqual(self.session.conditions_revision, 0)

    def test_credentials_in_chat_and_conditions_are_redacted_before_storage(self):
        self.provider.reply.return_value = consult_reply(notes=["api_key: abcdef123456", "조용한 곳"],
                                                        places=[])
        self.consult("예약번호 AB123456 입니다")
        sent = self.sent(self.provider.reply.call_args.args[0])
        self.assertNotIn("AB123456", sent)
        self.session.refresh_from_db()
        self.assertNotIn("abcdef123456", json.dumps(self.session.conditions))
        self.assertNotIn("AB123456", self.session.messages.first().content)

    def test_user_can_edit_conditions_and_stale_revision_is_rejected(self):
        self.consult()
        url = self.conditions_url()
        edited = self.client.patch(url, {"expected_revision": 1, "pace": "ACTIVE", "notes": [],
                                         "places": [{"query": "해운대", "day_index": 1, "meal": None}]}, format="json")
        self.assertEqual(edited.status_code, 200, edited.data)
        self.assertEqual((edited.data["pace"], edited.data["revision"], edited.data["places"][0]["day_index"]),
                         ("ACTIVE", 2, 1))
        self.assertEqual(self.client.patch(url, {"expected_revision": 1, "pace": "RELAXED"}, format="json").status_code, 409)
        for bad in ({"places": [{"query": "해운대", "day_index": 4}]}, {"pace": "FAST"}, {"owner": 1},
                    {"places": [{"query": "해운대", "destination_id": 99}]}):
            with self.subTest(bad=bad):
                self.assertEqual(self.client.patch(url, {"expected_revision": 2, **bad}, format="json").status_code, 400)
        self.assertEqual(self.client.get(url).data["revision"], 2)

    def test_condition_edit_during_slow_reply_conflicts_and_keeps_the_user_edit(self):
        def slow_reply(history, **options):
            self.client.patch(self.conditions_url(), {"expected_revision": 0, "notes": ["내가 고친 조건"]}, format="json")
            return consult_reply()
        self.provider.reply.side_effect = slow_reply
        self.assertEqual(self.consult().status_code, 409)
        self.assertFalse(ChatMessage.objects.exists())
        self.assertEqual(self.client.get(self.conditions_url()).data["notes"], ["내가 고친 조건"])

    def test_consult_timeout_keeps_conditions_and_allows_retry(self):
        self.consult()
        before = self.client.get(self.conditions_url()).data
        self.provider.reply.side_effect = AdapterFailure(ErrorCode.UPSTREAM_TIMEOUT, message="synthetic-detail")
        with self.assertLogs("django.request", level="ERROR"):
            failed = self.consult("다시 질문")
        self.assertEqual(failed.status_code, 504)
        self.assertNotIn("synthetic-detail", failed.content.decode())
        self.assertEqual(self.client.get(self.conditions_url()).data, before)
        self.provider.reply.side_effect = None
        self.assertEqual(self.consult("다시 질문").status_code, 201)

    # --- 초안과 승인 -------------------------------------------------------------------------

    def test_draft_uses_validated_conditions_only_and_does_not_touch_schedule(self):
        self.consult()
        with patch("assistant.proposals.request_reply", return_value=self.proposal_output()) as gms:
            result = self.draft()
        self.assertEqual(result.status_code, 201, result.data)
        proposal = AIProposal.objects.get()
        self.assertEqual((proposal.trip_id, proposal.request_type, proposal.status), (self.tid, "GENERATE", "VALIDATED"))
        self.assertEqual(proposal.constraints["required_destination_ids"], [self.place.pk])
        self.assertEqual(proposal.constraints["day_hints"], [{"destination_id": self.place.pk, "day_index": 2, "meal": "LUNCH"}])
        self.assertEqual((proposal.constraints["pace"], proposal.constraints["minimize_walking"]), ("RELAXED", True))
        self.assertEqual(proposal.request_reason, "여유로운 일정")
        sent = self.sent(gms.call_args.args[0])
        for forbidden in (HAEUNDAE, "synthetic-consult-place", "부모님", "걷는 거리", "전달하지 않을 비공개 제목"):
            self.assertNotIn(forbidden, sent)
        self.assertIn('"preferred_day": 2', sent)
        self.assertIn('"meal": "LUNCH"', sent)
        self.session.refresh_from_db()
        self.assertEqual(self.session.last_proposal_id, proposal.pk)
        self.assertEqual(result.data["conditions"]["last_proposal_id"], proposal.pk)
        self.assertEqual(Itinerary.objects.count(), 0)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_draft_requires_date_and_current_versions_and_valid_trip(self):
        self.consult()
        Trip.objects.filter(pk=self.tid).update(start_date=None)
        with patch("assistant.proposals.request_reply") as gms:
            undated = self.draft()
            self.assertEqual(undated.status_code, 400)
            self.assertIn("날짜", json.dumps(undated.data, ensure_ascii=False))
            Trip.objects.filter(pk=self.tid).update(start_date="2027-01-05")
            self.assertEqual(self.draft(expected_revision=0).status_code, 409)
            self.assertEqual(self.draft(expected_plan_version=7).status_code, 409)
            self.assertEqual(self.draft(extra=1).status_code, 400)
            gms.assert_not_called()
        self.assertFalse(AIProposal.objects.exists())

    def test_gms_timeout_on_draft_creates_nothing_then_retry_succeeds(self):
        self.consult()
        slow = Mock()
        slow.reply.side_effect = AdapterFailure(ErrorCode.UPSTREAM_TIMEOUT, message="synthetic-detail")
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=slow), \
                self.assertLogs("django.request", level="ERROR"):
            failed = self.draft()
        self.assertEqual(failed.status_code, 504)
        self.assertNotIn("synthetic-detail", failed.content.decode())
        self.session.refresh_from_db()
        self.assertFalse(AIProposal.objects.exists())
        self.assertIsNone(self.session.last_proposal_id)
        self.assertEqual(self.session.conditions["places"][0]["query"], "해운대")
        with patch("assistant.proposals.request_reply", return_value=self.proposal_output()):
            self.assertEqual(self.draft().status_code, 201)
        self.assertEqual(AIProposal.objects.count(), 1)

    def test_approval_applies_draft_with_existing_api_and_old_version_conflicts(self):
        self.consult()
        with patch("assistant.proposals.request_reply", return_value=self.proposal_output()):
            proposal = self.draft().data["proposal"]
        approval = reverse("ai-proposal-approval", args=[self.tid, proposal["id"]])
        stale = self.client.post(approval, {"selected_key": "1", "expected_plan_version": 5}, format="json")
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(Itinerary.objects.count(), 0)
        approved = self.client.post(approval, {"selected_key": "1", "expected_plan_version": 1}, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        item = Itinerary.objects.get()
        self.assertEqual((item.destination_id, item.day_index, item.title), (self.place.pk, 2, HAEUNDAE))
        self.assertEqual(approved.data["plan_version"], 2)
        history = self.client.get(reverse("replan-history", args=[self.tid]))
        self.assertEqual(history.data["count"], 1)
        # Re-approving after the plan moved on stays idempotent for the same key and is rejected for a stale draft.
        self.assertEqual(self.client.post(approval, {"selected_key": "1", "expected_plan_version": 1}, format="json").status_code, 200)

    def test_draft_made_before_a_plan_change_cannot_be_approved(self):
        self.consult()
        with patch("assistant.proposals.request_reply", return_value=self.proposal_output()):
            proposal = self.draft().data["proposal"]
        Trip.objects.filter(pk=self.tid).update(plan_version=2)
        result = self.client.post(reverse("ai-proposal-approval", args=[self.tid, proposal["id"]]),
                                  {"selected_key": "1", "expected_plan_version": 2}, format="json")
        self.assertEqual(result.status_code, 409)
        self.assertEqual(Itinerary.objects.count(), 0)

    def test_fixed_itinerary_is_protected_from_ai_changes(self):
        fixed = Itinerary.objects.create(trip_id=self.tid, city=self.seoul, title="고정 약속", day_index=1, end_day_index=1,
                                         sort_order=1, local_start_time="09:00", local_end_time="10:00", is_fixed=True)
        self.consult()
        move = json.dumps({"candidates": [{"changes": [
            {"action": "MOVE", "ref": "I1", "day_index": 2, "sort_order": 1, "start": "09:00", "end": "10:00"}]}]})
        with patch("assistant.proposals.request_reply", return_value=move):
            proposal = self.draft().data["proposal"]
        self.assertEqual(proposal["status"], "REJECTED")
        self.assertIn("ITINERARY_PROTECTED", proposal["candidates"][0]["issues"])
        fixed.refresh_from_db()
        self.assertEqual(fixed.day_index, 1)

    def test_unmet_day_hint_is_reported_as_a_warning(self):
        self.consult()
        with patch("assistant.proposals.request_reply", return_value=self.proposal_output(day=3)):
            candidate = self.draft().data["proposal"]["candidates"][0]
        self.assertIn("DAY_HINT_NOT_MET", candidate["warnings"])

    def test_place_made_unavailable_after_consult_is_dropped_from_the_draft(self):
        self.consult()
        Destination.objects.filter(pk=self.place.pk).update(is_active=False)
        with patch("assistant.proposals.request_reply", return_value='{"candidates": []}'):
            result = self.draft()
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(AIProposal.objects.get().constraints["required_destination_ids"], [])
        self.assertIsNone(result.data["conditions"]["places"][0]["destination_id"])
