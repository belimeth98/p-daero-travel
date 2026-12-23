import json
from datetime import datetime, timezone as utc
from types import SimpleNamespace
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

    def test_no_places_returns_resumable_empty_draft_without_ai_or_schedule_changes(self):
        self.session.conditions = {'notes': ['여유로운 일정']}
        self.session.save(update_fields=['conditions'])
        self.place.is_active = False
        self.place.save(update_fields=['is_active'])
        with patch('assistant.proposals.request_reply') as provider:
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['proposal']['status'], 'REJECTED')
        self.assertEqual(response.data['proposal']['candidates'], [])
        self.assertEqual(response.data['conditions']['last_proposal_id'], response.data['proposal']['id'])
        resumed = self.client.get(self.conditions_url())
        self.assertEqual(resumed.data['last_proposal_id'], response.data['proposal']['id'])
        self.assertEqual(resumed.data['revision'], 0)
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())
        self.assertFalse(ChatMessage.objects.filter(session=self.session).exists())
        provider.assert_not_called()

    def test_greeting_is_not_a_condition_and_draft_asks_for_preferences(self):
        with patch('assistant.chat.GmsResponsesAdapter.from_environment') as provider:
            response = self.client.post(reverse('ai-consult-message', args=[self.session.pk]),
                                        {'content': '안녕하세요!!'}, format='json')
            self.assertEqual(response.status_code, 201, response.data)
            self.assertEqual(response.data['conditions']['notes'], [])
            draft = self.draft()
        self.assertEqual(draft.status_code, 400, draft.data)
        self.assertIn('조건', str(draft.data))
        provider.assert_not_called()
        self.assertFalse(AIProposal.objects.filter(trip_id=self.tid).exists())
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())

    def test_old_greeting_note_is_sanitized_and_manual_greeting_is_rejected(self):
        self.session.conditions = {'notes': ['안녕하세요']}
        self.session.save(update_fields=['conditions'])
        response = self.client.get(self.conditions_url())
        self.assertEqual(response.data['notes'], [])
        self.assertIsNone(response.data['last_proposal_id'])
        with patch('assistant.proposals.request_reply') as provider:
            self.assertEqual(self.draft().status_code, 400)
        provider.assert_not_called()
        response = self.client.patch(self.conditions_url(),
            {'expected_revision': 0, 'notes': ['안녕하세요']}, format='json')
        self.assertEqual(response.status_code, 400)
        self.session.refresh_from_db()
        self.assertEqual(self.session.conditions_revision, 0)

    def test_greeting_preserves_real_conditions(self):
        self.consult()
        before = self.client.get(self.conditions_url()).data
        self.provider.reset_mock()
        response = self.consult('감사합니다')
        self.assertEqual(response.status_code, 201, response.data)
        for key in ('notes', 'pace', 'walk_less', 'places'):
            self.assertEqual(response.data['conditions'][key], before[key])
        self.provider.reply.assert_not_called()

    def test_security_request_prefers_candidates_even_when_model_drops_the_topic(self):
        related = Destination.objects.create(provider='TOURAPI', external_id='synthetic-security',
            city=self.seoul, name='합성 통일전망대', category_code='CULTURE')
        self.provider.reply.return_value = consult_reply(pace=None, walk_less=False, places=[], notes=[])
        response = self.consult('북한 관련된 곳도 추천해줘')
        self.assertIn('안보·통일 관련 관광지', response.data['conditions']['notes'])
        with patch('assistant.proposals.request_reply', return_value=self.proposal_output()) as provider:
            draft = self.draft()
        self.assertEqual(draft.status_code, 201, draft.data)
        changes = draft.data['proposal']['candidates'][0]['changes']
        self.assertEqual(changes[0]['destination_id'], related.pk)
        sent = json.loads(provider.call_args.args[0][1]['content'])
        # Only the matching place is marked as wanted; the other one may fill a free slot.
        self.assertEqual([place.get('priority') for place in sent['places']], [1, None])
        self.assertNotIn(related.name, str(sent))
        self.assertNotIn(related.external_id, str(sent))

    def test_security_request_without_matches_returns_no_match_instead_of_default_places(self):
        self.session.conditions = {'notes': ['안보·통일 관련 관광지']}
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply') as provider:
            response = self.draft()
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn('조건을 다시 입력', str(response.data))
        provider.assert_not_called()
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())

    def test_unmatched_theme_does_not_recycle_existing_unrelated_items(self):
        item = Itinerary.objects.create(trip_id=self.tid, city=self.seoul, title='기존 합성 일정',
            day_index=1, end_day_index=1, sort_order=1, start_timezone='Asia/Seoul', end_timezone='Asia/Seoul')
        self.session.conditions = {'notes': ['안보·통일 관련 관광지']}
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply') as provider:
            response = self.draft()
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn('조건을 다시 입력', str(response.data))
        provider.assert_not_called()
        self.assertEqual(Itinerary.objects.get(pk=item.pk).title, '기존 합성 일정')

    def test_explicit_place_is_preserved_when_theme_limits_optional_suggestions(self):
        Destination.objects.create(provider='TOURAPI', external_id='synthetic-required-security',
            city=self.seoul, name='합성 통일전망대', category_code='CULTURE')
        self.consult()
        self.session.refresh_from_db()
        self.session.conditions['notes'] = ['안보·통일 관련 관광지']
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply', return_value=self.proposal_output()):
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['proposal']['candidates'][0]['changes'][0]['destination_id'], self.place.pk)

    def test_explicit_theme_cancellation_removes_model_retained_note(self):
        self.provider.reply.return_value = consult_reply(places=[], notes=['안보·통일 관련 관광지'])
        response = self.consult('북한 말고 자연 경관 위주로 해줘')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['conditions']['notes'], [])

    def test_changed_conditions_clear_old_draft_but_greeting_does_not(self):
        self.consult()
        with patch('assistant.proposals.request_reply', return_value=self.proposal_output()):
            proposal = self.draft().data['proposal']
        self.assertEqual(self.consult('안녕하세요').data['conditions']['last_proposal_id'], proposal['id'])
        self.session.refresh_from_db()
        response = self.client.patch(self.conditions_url(),
            {'expected_revision': self.session.conditions_revision, 'notes': ['자연 위주']}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(response.data['last_proposal_id'])
        self.assertTrue(AIProposal.objects.filter(pk=proposal['id']).exists())

    def test_unmatched_note_stops_draft_even_with_other_valid_conditions(self):
        for notes, pace in [(['가나다라마바사'], None), (['asdfqwer'], None),
                            (['여유로운 일정', '가나다라마바사'], 'RELAXED'),
                            (['바다', '가나다라마바사'], None), (['빙하 관광지'], None)]:
            self.session.conditions = {'notes': notes, 'pace': pace}
            self.session.save(update_fields=['conditions'])
            with self.subTest(notes=notes), patch('assistant.proposals.request_reply') as gms, \
                    patch('assistant.consult.kakao_confirms') as kakao:
                response = self.draft()
            self.assertEqual(response.status_code, 400, response.data)
            self.assertIn('조건을 다시 입력', str(response.data))
            gms.assert_not_called()
            kakao.assert_not_called()
        self.assertFalse(AIProposal.objects.filter(trip_id=self.tid).exists())
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_supported_note_leads_the_actual_proposal_candidates(self):
        Destination.objects.create(provider='TOURAPI', external_id='synthetic-unrelated-culture',
            city=self.seoul, name='합성 과학박물관', category_code='CULTURE')
        self.session.conditions = {'notes': ['바다 위주로']}
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply', return_value=self.proposal_output()) as gms:
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        sent = json.loads(gms.call_args.args[0][1]['content'])
        # Only the matching place is marked as wanted; the other one may fill a free slot.
        self.assertEqual([place.get('priority') for place in sent['places']], [1, None])
        self.assertEqual(response.data['proposal']['candidates'][0]['changes'][0]['destination_id'], self.place.pk)

    def test_legacy_draft_is_hidden_when_its_note_cannot_match_catalog(self):
        self.consult()
        with patch('assistant.proposals.request_reply', return_value=self.proposal_output()):
            proposal = self.draft().data['proposal']
        self.session.refresh_from_db()
        self.session.conditions = {'notes': ['가나다라마바사']}
        self.session.save(update_fields=['conditions'])
        response = self.client.get(self.conditions_url())
        self.assertIsNone(response.data['last_proposal_id'])
        self.assertEqual(response.data['notes'], ['가나다라마바사'])
        with patch('assistant.proposals.request_reply') as gms:
            self.assertEqual(self.draft().status_code, 400)
        gms.assert_not_called()
        self.assertEqual(AIProposal.objects.filter(trip_id=self.tid).count(), 1)
        self.assertTrue(AIProposal.objects.filter(pk=proposal['id']).exists())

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
            self.client.patch(self.conditions_url(), {"expected_revision": 0, "notes": ["오전은 천천히"]}, format="json")
            return consult_reply()
        self.provider.reply.side_effect = slow_reply
        self.assertEqual(self.consult().status_code, 409)
        self.assertFalse(ChatMessage.objects.exists())
        self.assertEqual(self.client.get(self.conditions_url()).data["notes"], ["오전은 천천히"])

    def test_invalid_manual_note_is_not_saved_and_does_not_clear_valid_draft(self):
        self.consult()
        with patch('assistant.proposals.request_reply', return_value=self.proposal_output()):
            proposal = self.draft().data['proposal']
        before = self.client.get(self.conditions_url()).data
        for notes in [['가나다라마바사'], ['여유로운 일정', 'asdfqwer'], ['빙하']]:
            with self.subTest(notes=notes), patch('assistant.proposals.request_reply') as provider:
                response = self.client.patch(self.conditions_url(),
                    {'expected_revision': before['revision'], 'notes': notes}, format='json')
            self.assertEqual(response.status_code, 400, response.data)
            self.assertIn('반영하지 않았어요', str(response.data))
            self.assertEqual(self.client.get(self.conditions_url()).data, before)
            provider.assert_not_called()
        self.assertEqual(before['last_proposal_id'], proposal['id'])
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())

    def test_valid_manual_note_is_added_and_legacy_invalid_notes_can_be_removed(self):
        response = self.client.patch(self.conditions_url(),
            {'expected_revision': 0, 'notes': ['바다 위주로']}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['notes'], ['바다 위주로'])
        self.session.refresh_from_db()
        self.session.conditions = {'notes': ['가나다라마바사', 'asdfqwer']}
        self.session.save(update_fields=['conditions'])
        response = self.client.patch(self.conditions_url(),
            {'expected_revision': 1, 'notes': ['asdfqwer']}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        response = self.client.patch(self.conditions_url(),
            {'expected_revision': 2, 'notes': []}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['notes'], [])

    def test_photo_preferences_can_be_registered_manually_and_from_chat(self):
        for index, note in enumerate(['사진명소', '사진 명소', '포토존', '사진 찍기 좋은 곳']):
            response = self.client.patch(self.conditions_url(),
                {'expected_revision': index, 'notes': [note]}, format='json')
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data['notes'], [note])
        self.provider.reply.return_value = consult_reply(places=[], notes=['사진 명소'])
        response = self.consult('사진 명소 추천해줘')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['conditions']['notes'], ['사진 명소'])
        self.assertNotIn('반영하지 않았어요', response.data['assistant_message']['content'])

    def test_theme_menu_exposes_availability_and_accepts_different_categories_together(self):
        Destination.objects.create(provider='TOURAPI', external_id='synthetic-menu-food',
            city=self.seoul, name='합성 음식점', category_code='FOOD')
        response = self.client.get(self.conditions_url())
        available = {option['value']: option['available'] for option in response.data['theme_options']}
        self.assertEqual(len(available), 8)
        self.assertTrue(available['사진·풍경'])
        self.assertTrue(available['음식점'])
        self.assertFalse(available['숲·호수'])
        response = self.client.patch(self.conditions_url(),
            {'expected_revision': 0, 'notes': ['바다·해변', '음식점']}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['notes'], ['바다·해변', '음식점'])
        response = self.client.patch(self.conditions_url(),
            {'expected_revision': 1, 'notes': ['숲·호수', '음식점']}, format='json')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(self.client.get(self.conditions_url()).data['notes'], ['바다·해변', '음식점'])

    def test_large_theme_does_not_displace_other_selected_themes_in_the_candidate_pool(self):
        self.place.is_active = False
        self.place.save(update_fields=['is_active'])
        for index in range(30):
            Destination.objects.create(provider='TOURAPI', external_id=f'synthetic-menu-forest-{index}',
                city=self.seoul, name=f'합성 숲 {index}', category_code='ATTRACTION')
        Destination.objects.create(provider='TOURAPI', external_id='synthetic-menu-late-sea',
            city=self.seoul, name='합성 해변', category_code='ATTRACTION')
        Destination.objects.create(provider='TOURAPI', external_id='synthetic-menu-late-food',
            city=self.seoul, name='합성 음식점', category_code='FOOD')
        self.session.conditions = {'notes': ['숲·호수', '바다·해변', '음식점']}
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply', return_value='{"candidates":[]}') as provider:
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        context = json.loads(provider.call_args.args[0][1]['content'])
        self.assertEqual(context['requested_interest_slots'], [1, 2, 3])
        self.assertEqual(len(context['places']), 18)
        self.assertEqual({slot for row in context['places'] for slot in row['interest_slots']}, {1, 2, 3})
        self.assertNotIn('합성', str(context))
        self.assertNotIn('synthetic-menu', str(context))

    def test_photo_preference_draft_prefers_matches_and_does_not_call_ai_for_no_match(self):
        Destination.objects.create(provider='TOURAPI', external_id='synthetic-photo-unrelated',
            city=self.seoul, name='합성 음식점', category_code='FOOD')
        response = self.client.patch(self.conditions_url(),
            {'expected_revision': 0, 'notes': ['사진 명소']}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        with patch('assistant.proposals.request_reply', return_value=self.proposal_output()) as gms:
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        # Only the matching place is marked as wanted; the other one may fill a free slot.
        self.assertEqual([place.get('priority') for place in json.loads(gms.call_args.args[0][1]['content'])['places']], [1, None])
        Destination.objects.filter(pk=self.place.pk).update(is_active=False)
        with patch('assistant.proposals.request_reply') as gms:
            response = self.draft()
        self.assertEqual(response.status_code, 400, response.data)
        gms.assert_not_called()

    def test_invalid_extracted_notes_are_not_registered_and_chat_explains_why(self):
        self.consult()
        before = self.client.get(self.conditions_url()).data
        self.provider.reply.return_value = consult_reply(pace='ACTIVE', walk_less=False,
            places=[], notes=['가나다라마바사'])
        response = self.consult('가나다라마바사')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn('반영하지 않았어요', response.data['assistant_message']['content'])
        for key in ('notes', 'places', 'pace', 'walk_less', 'last_proposal_id'):
            self.assertEqual(response.data['conditions'][key], before[key])
        self.assertEqual(ChatMessage.objects.filter(session=self.session).count(), 4)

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

    def start_trip_yesterday(self):
        from datetime import timedelta
        from django.utils import timezone
        start = timezone.localdate() - timedelta(days=1)
        Trip.objects.filter(pk=self.tid).update(start_date=start)

    def test_replan_purpose_tells_the_model_the_trip_is_underway(self):
        self.start_trip_yesterday()
        url = reverse("ai-consult-message", args=[self.session.pk])
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider):
            result = self.client.post(url, {"content": "일정이 밀렸어요", "purpose": "REPLAN"}, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        sent = self.sent(self.provider.reply.call_args.args[0])
        self.assertIn('"today_day_index": 2', sent)
        self.assertIn("남은 일정을 조정", sent)
        self.consult()
        self.assertNotIn("today_day_index", self.sent(self.provider.reply.call_args.args[0]))
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider):
            bad = self.client.post(url, {"content": "안녕", "purpose": "OTHER"}, format="json")
        self.assertEqual(bad.status_code, 400)

    def test_replan_draft_is_a_replan_proposal_limited_to_days_ahead(self):
        self.start_trip_yesterday()
        self.consult()
        with patch("assistant.proposals.request_reply", return_value=self.proposal_output(day=3)):
            result = self.draft(purpose="REPLAN")
        self.assertEqual(result.status_code, 201, result.data)
        proposal = AIProposal.objects.get()
        self.assertEqual(proposal.request_type, "REPLAN")
        self.assertEqual(proposal.constraints["from_day_index"], 2)
        self.assertIsNotNone(proposal.constraints["not_before"])
        self.assertEqual(self.draft(purpose="NOPE").status_code, 400)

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
        with patch('assistant.consult.kakao_confirms', return_value=False), patch("assistant.proposals.request_reply") as gms:
            result = self.draft()
        self.assertEqual(result.status_code, 400, result.data)
        self.assertIn('조건을 다시 입력', str(result.data))
        self.assertFalse(AIProposal.objects.exists())
        gms.assert_not_called()


class KakaoPlaceCheckTests(TripConsultTests):
    """A place missing from the catalog is confirmed live and joins the draft as the user's own named place."""

    def run(self, result=None):
        if type(self) is KakaoPlaceCheckTests and self._testMethodName in TripConsultTests.__dict__:
            return None
        return super().run(result)

    def unknown_place(self, name="금진항"):
        self.provider.reply.return_value = consult_reply(places=[{"query": name, "day_index": 2, "meal": None}])
        self.assertEqual(self.consult().status_code, 201)

    def kakao(self, *names, ok=True):
        adapter = Mock()
        adapter.fetch.return_value = Mock(ok=ok, data=[SimpleNamespace(name=name) for name in names])
        return patch("assistant.consult.KakaoLocalAdapter", return_value=adapter), adapter

    def manual_output(self):
        return json.dumps({"candidates": [{"changes": [
            {"action": "ADD", "ref": "M1", "day_index": 2, "sort_order": 1, "start": "10:00", "end": "11:00"}]}]})

    def test_place_confirmed_by_kakao_is_added_by_the_users_own_name_only(self):
        self.unknown_place()
        patcher, adapter = self.kakao("금진항", "다른 가게")
        with patcher, patch("assistant.proposals.request_reply", return_value=self.manual_output()) as gms:
            result = self.draft()
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["place_checks"], [{"query": "금진항", "status": "added"}])
        self.assertIn("금진항", adapter.fetch.call_args.args[0].text)
        proposal = AIProposal.objects.get()
        self.assertEqual([place["name"] for place in proposal.constraints["manual_places"]], ["금진항"])
        self.assertEqual(proposal.status, "VALIDATED")
        self.assertNotIn("다른 가게", json.dumps(proposal.constraints, ensure_ascii=False))
        self.assertNotIn("다른 가게", self.sent(gms.call_args.args[0]))
        self.assertEqual(Itinerary.objects.count(), 0)

    def test_missing_place_requests_new_conditions_and_lookup_failure_stays_a_service_error(self):
        self.unknown_place("없는 장소 이름")
        patcher, _ = self.kakao("전혀 다른 곳")
        with patcher, patch("assistant.proposals.request_reply") as gms:
            missing = self.draft()
        self.assertEqual(missing.status_code, 400, missing.data)
        self.assertIn('조건을 다시 입력', str(missing.data))
        gms.assert_not_called()
        patcher, _ = self.kakao(ok=False)
        with patcher, patch("assistant.proposals.request_reply") as gms:
            failed = self.draft()
        self.assertEqual(failed.status_code, 503, failed.data)
        self.assertNotIn('조건을 다시 입력', str(failed.data))
        self.assertFalse(AIProposal.objects.exists())
        gms.assert_not_called()

    def test_catalog_places_never_call_kakao(self):
        self.consult()
        patcher, adapter = self.kakao("해운대")
        with patcher, patch("assistant.proposals.request_reply", return_value=self.proposal_output()):
            result = self.draft()
        self.assertEqual(result.data["place_checks"], [])
        adapter.fetch.assert_not_called()

    def test_directly_named_place_carries_its_day_and_meal_to_the_model(self):
        self.provider.reply.return_value = consult_reply(places=[{"query": "금진항", "day_index": 2, "meal": "LUNCH"}])
        self.consult()
        patcher, _ = self.kakao("금진항")
        with patcher, patch("assistant.proposals.request_reply", return_value=self.manual_output()) as gms:
            self.assertEqual(self.draft().status_code, 201)
        sent = self.sent(gms.call_args.args[0])
        self.assertIn('"ref": "M1"', sent)
        self.assertIn('"preferred_day": 2', sent)
        self.assertNotIn("금진항", sent)
        place = AIProposal.objects.get().constraints["manual_places"][0]
        self.assertEqual((place["day_index"], place["meal"]), (2, "LUNCH"))

    def test_manual_place_on_the_wrong_day_is_warned_not_blocked(self):
        self.provider.reply.return_value = consult_reply(places=[{"query": "금진항", "day_index": 1, "meal": None}])
        self.consult()
        patcher, _ = self.kakao("금진항")
        with patcher, patch("assistant.proposals.request_reply", return_value=self.manual_output()):
            proposal = self.draft().data["proposal"]
        self.assertIn("DAY_HINT_NOT_MET", proposal["candidates"][0]["warnings"])
        self.assertTrue(proposal["candidates"][0]["selectable"])

    def test_place_already_on_the_schedule_is_not_added_twice(self):
        self.unknown_place()
        Itinerary.objects.create(trip_id=self.tid, city=self.seoul, title="금진항", day_index=1, end_day_index=1,
                                 sort_order=1, start_timezone="Asia/Seoul", end_timezone="Asia/Seoul")
        patcher, adapter = self.kakao("금진항")
        with patcher, patch("assistant.proposals.request_reply", return_value=self.proposal_output()):
            result = self.draft(expected_plan_version=1)
        self.assertEqual(result.data["place_checks"], [{"query": "금진항", "status": "exists"}])
        adapter.fetch.assert_not_called()

    # --- 초안 편집 후 승인 ---------------------------------------------------------------------

    def approve(self, proposal, edits=None, version=1):
        body = {"selected_key": proposal["candidates"][0]["key"], "expected_plan_version": version}
        if edits is not None:
            body["edits"] = edits
        return self.client.post(reverse("ai-proposal-approval", args=[self.tid, proposal["id"]]), body, format="json")

    def two_adds(self):
        output = json.dumps({"candidates": [{"changes": [
            {"action": "ADD", "ref": "D1", "day_index": 1, "sort_order": 1, "start": "10:00", "end": "11:00"},
            {"action": "ADD", "ref": "M1", "day_index": 1, "sort_order": 2, "start": "12:00", "end": "13:00"}]}]})
        self.provider.reply.return_value = consult_reply(places=[
            {"query": "해운대", "day_index": 1}, {"query": "금진항", "day_index": 1}])
        self.consult()
        patcher, _ = self.kakao("금진항")
        with patcher, patch("assistant.proposals.request_reply", return_value=output):
            return self.draft().data["proposal"]

    def test_edited_order_day_and_time_are_validated_and_applied(self):
        proposal = self.two_adds()
        edits = [{"index": 0, "day_index": 2, "sort_order": 2, "start": "15:00", "end": None},
                 {"index": 1, "day_index": 2, "sort_order": 1, "start": "09:30", "end": "10:30"}]
        result = self.approve(proposal, edits)
        self.assertEqual(result.status_code, 200, result.data)
        rows = {item.title: item for item in Itinerary.objects.all()}
        self.assertEqual((rows["금진항"].day_index, rows["금진항"].sort_order, rows["금진항"].local_start_time.isoformat()),
                         (2, 1, "09:30:00"))
        self.assertEqual((rows[HAEUNDAE].sort_order, rows[HAEUNDAE].local_end_time.isoformat()), (2, "16:00:00"))
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)

    def test_edits_that_break_the_schedule_are_rejected_and_nothing_changes(self):
        proposal = self.two_adds()
        overlap = [{"index": 0, "day_index": 1, "sort_order": 1, "start": "12:00", "end": "13:00"}]
        result = self.approve(proposal, overlap)
        self.assertEqual(result.status_code, 400)
        self.assertIn("TIME_OVERLAP", json.dumps(result.data, ensure_ascii=False))
        for bad in ([{"index": 9, "day_index": 1, "sort_order": 1, "start": None, "end": None}],
                    [{"index": 0, "day_index": 99, "sort_order": 1, "start": None, "end": None}],
                    [{"index": 0, "itinerary_id": 1, "day_index": 1, "sort_order": 1, "start": None, "end": None}]):
            self.assertEqual(self.approve(proposal, bad).status_code, 400)
        self.assertEqual(Itinerary.objects.count(), 0)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        self.assertEqual(self.approve(proposal).status_code, 200)

    def test_an_existing_item_can_be_moved_but_a_fixed_one_cannot(self):
        loose = Itinerary.objects.create(trip_id=self.tid, city=self.seoul, title="기존 산책", day_index=1,
                                         end_day_index=1, sort_order=8, start_timezone="Asia/Seoul",
                                         end_timezone="Asia/Seoul")
        fixed = Itinerary.objects.create(trip_id=self.tid, city=self.seoul, title="고정 약속", day_index=1,
                                         end_day_index=1, sort_order=9, is_fixed=True, start_timezone="Asia/Seoul",
                                         end_timezone="Asia/Seoul")
        Trip.objects.filter(pk=self.tid).update(plan_version=1)
        proposal = self.two_adds()
        shift = {"day_index": 1, "sort_order": 5, "start": None, "end": None}
        blocked = self.approve(proposal, [{"itinerary_id": fixed.pk, **shift}])
        self.assertEqual(blocked.status_code, 400, (blocked.data, proposal["status"], proposal["candidates"][0]["issues"]))
        edits = [{"index": 0, "day_index": 1, "sort_order": 3, "start": "10:00", "end": "11:00"},
                 {"index": 1, "day_index": 1, "sort_order": 4, "start": "12:00", "end": "13:00"},
                 {"itinerary_id": loose.pk, "day_index": 2, "sort_order": 1, "start": None, "end": None}]
        result = self.approve(proposal, edits)
        self.assertEqual(result.status_code, 200, result.data)
        loose.refresh_from_db()
        self.assertEqual((loose.day_index, loose.sort_order), (2, 1))

    # --- AI 없이 저장된 일정 직접 수정 -----------------------------------------------------------

    def make_items(self):
        first = Itinerary.objects.create(trip_id=self.tid, city=self.seoul, title="첫 일정", day_index=1, end_day_index=1,
                                         sort_order=1, local_start_time="09:00", local_end_time="10:00",
                                         start_at=datetime(2027, 1, 5, 0, tzinfo=utc.utc), end_at=datetime(2027, 1, 5, 1, tzinfo=utc.utc),
                                         start_timezone="Asia/Seoul", end_timezone="Asia/Seoul")
        second = Itinerary.objects.create(trip_id=self.tid, city=self.seoul, title="둘째 일정", day_index=1, end_day_index=1,
                                          sort_order=2, local_start_time="11:00", local_end_time="12:00",
                                          start_at=datetime(2027, 1, 5, 2, tzinfo=utc.utc), end_at=datetime(2027, 1, 5, 3, tzinfo=utc.utc),
                                          start_timezone="Asia/Seoul", end_timezone="Asia/Seoul")
        fixed = Itinerary.objects.create(trip_id=self.tid, city=self.seoul, title="고정", day_index=1, end_day_index=1,
                                         sort_order=3, is_fixed=True, local_start_time="18:00", local_end_time="19:00",
                                         start_timezone="Asia/Seoul", end_timezone="Asia/Seoul")
        return first, second, fixed

    def arrange(self, edits, version=1):
        return self.client.post(reverse("ai-consult-arrange", args=[self.session.pk]),
                                {"expected_plan_version": version, "edits": edits}, format="json")

    def test_saved_schedule_can_be_rearranged_without_calling_ai(self):
        first, second, fixed = self.make_items()
        with patch("assistant.proposals.request_reply") as gms, patch("assistant.chat.request_reply") as chat:
            result = self.arrange([
                {"itinerary_id": first.pk, "day_index": 1, "sort_order": 2, "start": "13:00:00", "end": None},
                {"itinerary_id": second.pk, "day_index": 1, "sort_order": 1, "start": "09:00", "end": "10:00"}])
            gms.assert_not_called()
            chat.assert_not_called()
        self.assertEqual(result.status_code, 200, result.data)
        first.refresh_from_db(); second.refresh_from_db()
        self.assertEqual((first.sort_order, first.local_start_time.isoformat(), first.local_end_time.isoformat()),
                         (2, "13:00:00", "14:00:00"))
        self.assertEqual((second.sort_order, second.local_start_time.isoformat()), (1, "09:00:00"))
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)
        proposal = AIProposal.objects.get()
        self.assertEqual((proposal.status, proposal.request_reason), ("APPROVED", "직접 수정"))
        self.session.refresh_from_db()
        self.assertEqual(self.session.last_proposal_id, proposal.pk)
        self.assertEqual(result.data["plan_version"], 2)

    def test_arrange_rejects_overlap_fixed_items_stale_versions_and_foreign_ids(self):
        first, second, fixed = self.make_items()
        overlap = self.arrange([{"itinerary_id": first.pk, "day_index": 1, "sort_order": 1, "start": "11:30", "end": "12:30"}])
        self.assertEqual(overlap.status_code, 400)
        self.assertIn("TIME_OVERLAP", json.dumps(overlap.data, ensure_ascii=False))
        locked = self.arrange([{"itinerary_id": fixed.pk, "day_index": 2, "sort_order": 1, "start": None, "end": None}])
        self.assertEqual(locked.status_code, 400)
        self.assertEqual(self.arrange([{"itinerary_id": 999999, "day_index": 1, "sort_order": 9, "start": None, "end": None}]).status_code, 400)
        self.assertEqual(self.arrange([{"itinerary_id": first.pk, "day_index": 2, "sort_order": 1, "start": None, "end": None}], version=5).status_code, 409)
        self.assertEqual(self.arrange([{"index": 0, "day_index": 1, "sort_order": 1, "start": None, "end": None}]).status_code, 400)
        self.assertEqual(self.arrange([]).status_code, 400)
        self.assertFalse(AIProposal.objects.filter(status="APPROVED").exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        self.client.force_login(self.other)
        self.assertEqual(self.arrange([{"itinerary_id": first.pk, "day_index": 1, "sort_order": 9, "start": None, "end": None}]).status_code, 404)

    def condition_places(self, response):
        return [place["query"] for place in response.data["conditions"]["places"]]

    def test_removed_places_stay_out_of_the_draft_even_after_the_chat_recommended_them(self):
        self.provider.reply.return_value = consult_reply(
            "[[해운대]], [[가상 수중도시]], [[합성 야경길]]을 넣어 볼게요.",
            places=[{"query": "해운대"}, {"query": "가상 수중도시"}])
        self.consult("해운대랑 가상 수중도시 가고 싶어")
        self.provider.reply.return_value = consult_reply(
            "[[가상 수중도시]]와 [[합성 야경길]]은 뺄게요.", places=[{"query": "해운대"}],
            removed_places=["합성 야경길"])
        response = self.consult("가상 수중도시랑 합성 야경길은 빼줘")
        self.assertEqual(self.condition_places(response), ["해운대"])
        self.assertEqual([row["query"] for row in response.data["conditions"]["recommendation_candidates"]], ["해운대"])
        with patch("assistant.proposals.request_reply", return_value=self.proposal_output()):
            drafted = self.draft()
        self.assertEqual(drafted.status_code, 201, drafted.data)
        self.assertNotIn("가상 수중도시", str(drafted.data["proposal"]))
        self.assertNotIn("합성 야경길", str(drafted.data["proposal"]))
        # 다시 요청하면 제외 목록에서 빠진다.
        self.provider.reply.return_value = consult_reply(
            "다시 넣을게요.", places=[{"query": "해운대"}, {"query": "가상 수중도시"}])
        response = self.consult("가상 수중도시 다시 넣어줘")
        self.assertIn("가상 수중도시",
                      [row["query"] for row in response.data["conditions"]["recommendation_candidates"]])

    def test_removing_a_condition_chip_also_drops_the_recommended_name(self):
        self.provider.reply.return_value = consult_reply(
            "[[해운대]]를 넣을게요.", places=[{"query": "해운대"}])
        revision = self.consult("해운대 가고 싶어").data["conditions"]["revision"]
        response = self.client.patch(self.conditions_url(), {"expected_revision": revision, "places": []},
                                     format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["recommendation_candidates"], [])

    def test_declining_or_asking_keeps_the_reply_instead_of_the_input_error(self):
        self.consult()
        for content, note in [("절은 가기 싫어", "절 제외"), ("회는 못 먹어. 빼줘", "회 제외"),
                              ("해운대 몇 시까지 해?", "해운대 운영 시간 문의")]:
            self.provider.reply.return_value = consult_reply("알겠어요.", notes=["여유로운 일정", note])
            with self.subTest(content=content):
                response = self.consult(content)
                self.assertEqual(response.data["assistant_message"]["content"], "알겠어요.")
                self.assertEqual(response.data["conditions"]["notes"], ["여유로운 일정"])

    def test_removal_is_applied_when_the_model_also_adds_an_unreadable_note(self):
        self.consult()
        self.provider.reply.return_value = consult_reply("해운대는 뺄게요.", places=[],
                                                         notes=["여유로운 일정", "해운대 제외"])
        response = self.consult("해운대는 빼줘")
        self.assertEqual(response.data["assistant_message"]["content"], "해운대는 뺄게요.")
        self.assertEqual(self.condition_places(response), [])

    def test_a_sight_in_another_city_is_not_scheduled_and_the_reply_says_so(self):
        from destinations.models import City
        other = City.objects.exclude(pk__in=Trip.objects.get(pk=self.tid).cities.values('city_id')).first()
        Destination.objects.create(provider='TOURAPI', external_id='synthetic-far-temple', city=other,
                                   name='합성 먼절 [유네스코 세계유산]', category_code='ATTRACTION')
        self.provider.reply.return_value = consult_reply(
            "[[합성 먼절]]도 넣을게요.", places=[{"query": "해운대"}, {"query": "합성 먼절"}])
        response = self.consult("해운대랑 합성 먼절 가고 싶어")
        self.assertEqual(self.condition_places(response), ["해운대"])
        self.assertEqual(response.data["conditions"]["recommendation_candidates"], [])
        self.assertIn("합성 먼절(" + other.name_ko + ")", response.data["assistant_message"]["content"])

    def test_unconfirmed_places_are_held_until_the_user_asks_again(self):
        self.provider.reply.return_value = consult_reply(
            "[[가상 수중도시]]는 확인하기 어려워요.", places=[{"query": "해운대"}],
            unconfirmed_places=["가상 수중도시"])
        response = self.consult("가상 수중도시도 넣어줘")
        self.assertEqual(self.condition_places(response), ["해운대"])
        self.assertEqual(response.data["conditions"]["recommendation_candidates"], [])
        # 사용자가 말하지 않았는데 모델이 다시 넣으면 받지 않는다.
        self.provider.reply.return_value = consult_reply(
            "네.", places=[{"query": "해운대"}, {"query": "가상 수중도시"}])
        self.assertEqual(self.condition_places(self.consult("바다가 좋아")), ["해운대"])
        self.assertEqual(self.condition_places(self.consult("가상 수중도시 정말 넣어줘")), ["해운대", "가상 수중도시"])

    def test_requested_meals_become_conditions_and_a_missing_meal_is_warned(self):
        self.provider.reply.return_value = consult_reply(meals=["DINNER", "DINNER"])
        self.assertEqual(self.consult().data["conditions"]["meals"], ["DINNER"])
        with patch("assistant.proposals.request_reply", return_value=self.proposal_output()) as provider:
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn('"requested_meals": ["DINNER"]', self.sent(provider.call_args.args[0]))
        candidate = response.data["proposal"]["candidates"][0]
        self.assertIn("DINNER_NOT_INCLUDED", candidate["warnings"])
        self.assertTrue(candidate["selectable"])
        self.session.refresh_from_db()
        removed = self.client.patch(self.conditions_url(), {"meals": [],
            "expected_revision": self.session.conditions_revision}, format="json")
        self.assertEqual(removed.data["meals"], [])

    def test_one_failed_answer_is_asked_again(self):
        self.provider.reply.side_effect = ["not json", consult_reply()]
        self.assertEqual(self.consult().status_code, 201)
        self.assertEqual(self.provider.reply.call_count, 2)
