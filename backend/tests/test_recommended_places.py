from unittest.mock import patch

from assistant.consult import add_recommendations, link_kakao_places, recommended_names
from assistant.models import ChatMessage, ChatSession
from assistant.proposal_schema import Constraints, ManualPlace
from destinations.models import Destination
from trips.models import Trip

from .test_ai_proposals import ProposalApiTestCase


class RecommendedPlaceTests(ProposalApiTestCase):
    def setUp(self):
        super().setUp()
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid)
        ChatMessage.objects.create(session=self.session, sequence=1, role='ASSISTANT', content='[[예전 장소]]')
        ChatMessage.objects.create(session=self.session, sequence=2, role='ASSISTANT',
                                   content='[[합성 호수공원]], [[합성성]], [[없는곳]]을 추천해요.')
        ChatMessage.objects.create(session=self.session, sequence=3, role='ASSISTANT', content='어떤 날이 좋아요?')

    def test_all_recommendations_enter_the_draft_constraints(self):
        park = Destination.objects.create(provider='KR_TOURIST_SITE', external_id='synthetic-lake',
                                          city=self.seoul, name='합성호수공원', category_code='ATTRACTION')
        constraints = Constraints()
        with patch('assistant.consult.kakao_confirms', side_effect=lambda city, name: name == '합성성') as kakao:
            add_recommendations(Trip.objects.get(pk=self.tid), self.session, constraints, verify=True)
        self.assertEqual(constraints.required_destination_ids, [park.pk])
        self.assertEqual([place.name for place in constraints.manual_places], ['합성성'])
        self.assertIn('예전 장소', [call.args[1] for call in kakao.call_args_list])

    def test_default_copies_missing_domestic_names_and_does_not_require_a_map_search(self):
        constraints = Constraints()
        with patch('assistant.consult.kakao_confirms') as kakao:
            checks = add_recommendations(Trip.objects.get(pk=self.tid), self.session, constraints)
        self.assertEqual([place.name for place in constraints.manual_places], ['예전 장소', '합성 호수공원', '합성성', '없는곳'])
        self.assertTrue(all(check['status'] == 'copied' for check in checks))
        self.assertTrue(all(place.google_place_id is None for place in constraints.manual_places))
        kakao.assert_not_called()

    def test_capacity_is_reported_without_turning_chat_names_into_other_places(self):
        self.session.messages.filter(sequence=2).update(content=' '.join(f'[[합성 장소{i}]]' for i in range(8)))
        constraints = Constraints(pace='RELAXED')
        trip = Trip.objects.get(pk=self.tid)
        trip.duration_days = 1
        checks = add_recommendations(trip, self.session, constraints)
        self.assertEqual(len(constraints.manual_places), 3)
        self.assertEqual([place.name for place in constraints.manual_places], ['예전 장소', '합성 장소0', '합성 장소1'])
        self.assertEqual(sum(check['status'] == 'deferred' for check in checks), 6)

    def test_repeated_spelling_variations_are_deduplicated_in_first_mention_order(self):
        ChatMessage.objects.create(session=self.session, sequence=4, role='USER', content='[[사용자 입력]]')
        ChatMessage.objects.create(session=self.session, sequence=5, role='ASSISTANT',
                                   content='[[합성호수공원]], [[없는곳]], [[  새로운 장소  ]], [[SYNTHETIC PARK]]')
        ChatMessage.objects.create(session=self.session, sequence=6, role='ASSISTANT',
                                   content='[[synthetic park]]와 [[새로운장소]]')
        self.assertEqual(recommended_names(self.session),
                         ['예전 장소', '합성 호수공원', '합성성', '없는곳', '새로운 장소', 'SYNTHETIC PARK'])

    def test_old_recommendations_do_not_disappear_after_ten_replies_and_sessions_are_isolated(self):
        for sequence in range(4, 18):
            ChatMessage.objects.create(session=self.session, sequence=sequence, role='ASSISTANT', content='조건을 확인했어요.')
        other = ChatSession.objects.create(user=self.user, trip_id=self.tid)
        ChatMessage.objects.create(session=other, sequence=1, role='ASSISTANT', content='[[다른 상담 장소]]')
        self.assertEqual(recommended_names(self.session), ['예전 장소', '합성 호수공원', '합성성', '없는곳'])
        self.assertEqual(recommended_names(other), ['다른 상담 장소'])

    def test_an_earlier_recommendation_can_still_be_explicitly_excluded(self):
        constraints = Constraints()
        checks = add_recommendations(Trip.objects.get(pk=self.tid), self.session, constraints, skip=['예전 장소'])
        self.assertEqual(checks[0]['status'], 'excluded')
        self.assertNotIn('예전 장소', [place.name for place in constraints.manual_places])

    def test_saved_history_consumes_no_new_place_capacity(self):
        self.session.messages.filter(sequence=1).update(content='[[저장 장소1]] [[저장 장소2]] [[저장 장소3]]')
        for index in range(1, 4):
            self.itinerary(title=f'저장 장소{index}', sort_order=index)
        constraints = Constraints(pace='RELAXED')
        trip = Trip.objects.get(pk=self.tid)
        trip.duration_days = 1
        checks = add_recommendations(trip, self.session, constraints)
        self.assertEqual([check['status'] for check in checks], ['exists'] * 3 + ['copied'] * 3)
        self.assertEqual(len(constraints.manual_places), 3)

    def test_total_capacity_includes_explicit_conditions_and_catalog_places(self):
        Destination.objects.create(provider='KR_TOURIST_SITE', external_id='synthetic-lake',
                                   city=self.seoul, name='합성호수공원', category_code='ATTRACTION')
        constraints = Constraints(manual_places=[ManualPlace(name=f'명시 장소{i}', city_id=self.seoul.pk) for i in range(11)])
        checks = add_recommendations(Trip.objects.get(pk=self.tid), self.session, constraints)
        self.assertEqual(len(constraints.manual_places) + len(constraints.required_destination_ids), 12)
        self.assertEqual(checks[0]['status'], 'copied')
        self.assertTrue(all(check['status'] == 'deferred' for check in checks[1:]))

    def link(self, answers, *names, **fields):
        constraints = Constraints(manual_places=[ManualPlace(name=name, city_id=self.seoul.pk, **fields)
                                                 for name in names])
        checks = [{'query': name, 'status': 'copied'} for name in names]
        with patch('assistant.consult.kakao_confirms', side_effect=lambda city, name: answers[name]) as kakao:
            link_kakao_places(Trip.objects.get(pk=self.tid), constraints, checks)
        return constraints.manual_places, kakao

    def test_copied_names_are_linked_only_when_one_kakao_place_is_certain(self):
        places, _ = self.link({'합성 카페': '101', '합성 거리': True, '없는곳': False}, '합성 카페', '합성 거리', '없는곳')
        self.assertEqual([place.name for place in places], ['합성 카페', '합성 거리', '없는곳'])
        self.assertEqual([place.kakao_place_id for place in places], ['101', None, None])

    def test_a_kakao_place_already_scheduled_or_linked_is_not_linked_twice(self):
        item = self.itinerary(title='저장한 곳', sort_order=1)
        type(item).objects.filter(pk=item.pk).update(kakao_place_id='101')
        places, _ = self.link({'합성 카페': '101', '합성 식당': '102', '합성 식당 본점': '102'},
                              '합성 카페', '합성 식당', '합성 식당 본점')
        self.assertEqual([place.kakao_place_id for place in places], [None, '102', None])

    def test_a_failed_lookup_keeps_every_name_and_stops_asking(self):
        places, kakao = self.link({'합성 카페': None, '합성 식당': '102'}, '합성 카페', '합성 식당')
        self.assertEqual([place.kakao_place_id for place in places], [None, None])
        self.assertEqual(kakao.call_count, 1)
