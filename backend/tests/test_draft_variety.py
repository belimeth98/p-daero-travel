from collections import Counter
import json
from unittest.mock import patch

from django.urls import reverse

from assistant.models import ChatMessage, ChatSession
from assistant.place_variety import place_kind, repeated_type_preference
from destinations.models import Destination
from trips.itineraries import ItinerarySerializer
from trips.models import Itinerary, Trip
from trips.scheduling import validate_schedule

from .test_trips import TripApiTestCase


class DraftVarietyTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip(city_ids=[self.tokyo.pk], duration_days=2)
        self.tid = self.trip['id']
        self.beaches = [f'합성{i} 해변' for i in range(6)]
        self.other = ['합성 박물관', '합성 공원', '합성 카페']
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid,
                                                  conditions={'pace': 'BALANCED'})
        self.message = ChatMessage.objects.create(session=self.session, role='ASSISTANT', sequence=1,
            content=' '.join(f'[[{name}]]' for name in self.beaches + self.other))
        self.model = self.enterContext(patch('assistant.proposals.request_reply', side_effect=AssertionError('No model selection')))
        self.http = self.enterContext(patch('integrations.adapters.domestic.common.JsonClient.request',
                                            side_effect=AssertionError('No external lookup')))

    def draft(self):
        self.session.refresh_from_db()
        response = self.client.post(reverse('ai-consult-draft', args=[self.session.pk]),
            {'expected_revision': self.session.conditions_revision, 'expected_plan_version': 1}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['proposal']['status'], 'VALIDATED', response.data)
        self.assertTrue(response.data['proposal']['candidates'][0]['selectable'])
        return response.data

    def changes(self, data):
        return data['proposal']['candidates'][0]['changes']

    def name(self, change):
        return (change['manual_place']['name'] if change.get('manual_place')
                else Destination.objects.get(pk=change['destination_id']).name)

    def conditions(self, **values):
        self.session.refresh_from_db()
        response = self.client.patch(reverse('ai-consult-conditions', args=[self.session.pk]),
            {'expected_revision': self.session.conditions_revision, **values}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def test_six_beaches_become_one_per_day_with_other_types_and_remaining_candidates(self):
        data = self.draft()
        changes = self.changes(data)
        beach_rows = [row for row in changes if self.name(row) in self.beaches]
        self.assertEqual(len(beach_rows), 2)
        self.assertEqual(Counter(row['day_index'] for row in beach_rows), {1: 1, 2: 1})
        self.assertTrue(set(self.other) <= {self.name(row) for row in changes})
        self.assertEqual(sum(check['status'] == 'alternative' for check in data['place_checks']), 4)
        self.assertEqual(len(data['conditions']['recommendation_candidates']), 9)
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())
        # The pool comes from this consultation and survives a fresh conditions read.
        resumed = self.client.get(reverse('ai-consult-conditions', args=[self.session.pk])).data
        self.assertEqual(resumed['recommendation_candidates'], data['conditions']['recommendation_candidates'])
        self.model.assert_not_called()
        self.http.assert_not_called()

    def test_only_beach_candidates_are_not_replaced_with_invented_places(self):
        self.message.content = ' '.join(f'[[{name}]]' for name in self.beaches)
        self.message.save(update_fields=['content'])
        data = self.draft()
        self.assertEqual(len(self.changes(data)), 2)
        self.assertTrue({self.name(row) for row in self.changes(data)} <= set(self.beaches))
        self.assertEqual(len(data['conditions']['recommendation_candidates']), 6)

    def test_promoting_an_alternative_takes_priority_and_does_not_expand_same_type_count(self):
        initial = self.draft()
        self.assertNotIn(self.beaches[-1], {self.name(row) for row in self.changes(initial)})
        self.conditions(places=[{'query': self.beaches[-1]}])
        data = self.draft()
        names = [self.name(row) for row in self.changes(data)]
        self.assertIn(self.beaches[-1], names)
        self.assertEqual(sum(name in self.beaches for name in names), 2)
        self.assertEqual(len(names), len(set(names)))

    def test_explicitly_required_same_type_places_on_one_day_are_not_removed(self):
        self.conditions(places=[{'query': name, 'day_index': 1} for name in self.beaches[-2:]])
        data = self.draft()
        requested = [row for row in self.changes(data) if self.name(row) in self.beaches[-2:]]
        self.assertEqual(len(requested), 2)
        self.assertTrue(all(row['day_index'] == 1 for row in requested))
        self.assertEqual(data['proposal']['candidates'][0]['issues'], [])

    def test_repetition_preference_allows_all_six_beaches_and_persists(self):
        self.conditions(allow_similar_places=True)
        data = self.draft()
        self.assertTrue(set(self.beaches) <= {self.name(row) for row in self.changes(data)})
        self.assertTrue(data['conditions']['allow_similar_places'])
        self.assertTrue(self.client.get(reverse('ai-consult-conditions', args=[self.session.pk])).data['allow_similar_places'])
        self.conditions(allow_similar_places=False)
        mixed = self.draft()
        self.assertEqual(sum(self.name(row) in self.beaches for row in self.changes(mixed)), 2)

    def test_saved_beach_is_preserved_and_new_beach_goes_on_the_other_day(self):
        trip = Trip.objects.get(pk=self.tid)
        serializer = ItinerarySerializer(data={'city_id': self.tokyo.pk, 'title': '저장된 합성 해변',
            'day_index': 1, 'end_day_index': 1, 'sort_order': 1,
            'local_start_time': '09:00', 'local_end_time': '10:00'}, context={'trip': trip})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        saved = serializer.save(trip=trip, is_fixed=True)
        data = self.draft()
        beach_rows = [row for row in self.changes(data) if self.name(row) in self.beaches]
        self.assertEqual(len(beach_rows), 1)
        self.assertEqual(beach_rows[0]['day_index'], 2)
        saved.refresh_from_db()
        self.assertTrue(saved.is_fixed)
        self.assertEqual(saved.title, '저장된 합성 해변')

    def test_catalog_and_manual_candidates_share_the_same_daily_type_limit_and_save(self):
        catalog = Destination.objects.create(provider='WIKIDATA', external_id='Q990001', city=self.tokyo,
                                             name=self.beaches[0], category_code='ATTRACTION')
        data = self.draft()
        beach_rows = [row for row in self.changes(data) if self.name(row) in self.beaches]
        self.assertEqual(len(beach_rows), 2)
        self.assertIn(catalog.pk, [row.get('destination_id') for row in beach_rows])
        self.assertEqual({row['day_index'] for row in beach_rows}, {1, 2})
        proposal = data['proposal']
        response = self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal['id']]),
            {'expected_plan_version': 1, 'selected_key': '1'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        saved = Itinerary.objects.filter(trip_id=self.tid)
        self.assertEqual(saved.count(), 7)
        self.assertEqual(saved.filter(kind='VISIT').count(), 5)
        self.assertEqual(validate_schedule(saved)['conflicts'], [])

    def test_unknown_types_are_not_all_grouped_together_and_discarded(self):
        names = [f'분류하지 못한 합성 장소{i}' for i in range(6)]
        self.message.content = ' '.join(f'[[{name}]]' for name in names)
        self.message.save(update_fields=['content'])
        data = self.draft()
        self.assertEqual({self.name(row) for row in self.changes(data)}, set(names))

    def test_local_types_and_explicit_focus_do_not_confuse_preference_with_required_repetition(self):
        for name, kind in [('Bondi Beach', 'BEACH'), ('합성 비치 카페', 'CAFE'),
                           ('Beach Museum', 'MUSEUM'), ('합성 해변 전망대', 'VIEWPOINT'),
                           ('합성 미술관', 'GALLERY'), ('합성 놀이공원', 'ACTIVITY')]:
            self.assertEqual(place_kind(name), kind)
        self.assertEqual(place_kind('합성 비치 호텔'), '')
        self.assertFalse(repeated_type_preference('해변을 좋아해요'))
        self.assertTrue(repeated_type_preference('이번에는 해변만 가고 싶어'))
        self.assertTrue(repeated_type_preference('카페 위주로 다닐래'))
        self.assertTrue(repeated_type_preference('사진도 찍고 싶어', True))
        self.assertFalse(repeated_type_preference('해변만 말고 다양하게 가고 싶어', True))

    def test_chat_focus_preference_is_saved_and_cancelled_without_turning_likes_into_a_requirement(self):
        reply = json.dumps({'reply': '[[합성0 해변]]도 후보로 둘게요.',
                            'conditions': {'pace': 'BALANCED', 'places': [], 'notes': []}}, ensure_ascii=False)
        for text, expected in [('해변을 좋아해요', False), ('해변만 가고 싶어', True),
                               ('해변만 말고 다양하게 갈래', False)]:
            with patch('assistant.consult.request_reply', return_value=reply):
                response = self.client.post(reverse('ai-consult-message', args=[self.session.pk]),
                                             {'content': text}, format='json')
            self.assertEqual(response.status_code, 201, response.data)
            self.assertEqual(response.data['conditions']['allow_similar_places'], expected)
            self.assertEqual(response.data['conditions']['places'], [])
        self.model.assert_not_called()
        self.http.assert_not_called()
