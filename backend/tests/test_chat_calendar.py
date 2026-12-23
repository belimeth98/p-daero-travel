from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone

from assistant.models import ChatMessage, ChatSession
from destinations.models import Destination
from trips.models import Itinerary, Trip
from trips.scheduling import validate_schedule

from .test_trips import TripApiTestCase


class ChatCalendarTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip(city_ids=[self.tokyo.pk], duration_days=3)
        self.tid = self.trip['id']
        self.first = Destination.objects.create(provider='WIKIDATA', external_id='Q91001',
            city=self.tokyo, name='합성 오페라 명소', category_code='CULTURE')
        self.second = Destination.objects.create(provider='WIKIDATA', external_id='Q91002',
            city=self.tokyo, name='합성 바다 명소', category_code='ATTRACTION')
        self.manual_name = '채팅에만 있는 합성 의자'
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid,
            conditions={'pace': 'BALANCED'})
        ChatMessage.objects.create(session=self.session, sequence=1, role='ASSISTANT',
            content=f'[[{self.first.name}]], [[{self.manual_name}]], [[{self.second.name}]]를 추천해요.')
        self.model = self.enterContext(patch('assistant.proposals.request_reply', side_effect=AssertionError('No second model placement')))
        self.maps = self.enterContext(patch('integrations.adapters.domestic.common.JsonClient.request', side_effect=AssertionError('No external lookup')))

    def draft(self, **extra):
        return self.client.post(reverse('ai-consult-draft', args=[self.session.pk]),
            {'expected_revision': 0, 'expected_plan_version': 1, **extra}, format='json')

    def approve(self, proposal):
        return self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal['id']]),
            {'selected_key': '1', 'expected_plan_version': 1}, format='json')

    def test_three_chat_places_become_timed_rows_and_persist_in_actual_itinerary_api(self):
        response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        proposal = response.data['proposal']
        self.assertEqual(proposal['status'], 'VALIDATED')
        candidate = proposal['candidates'][0]
        self.assertTrue(candidate['selectable'])
        self.assertEqual(candidate['issues'], [])
        self.assertEqual(len(candidate['changes']), 3)
        self.assertTrue(all(change['start'] and change['end'] for change in candidate['changes']))
        self.assertEqual({change['day_index'] for change in candidate['changes']}, {1, 2, 3})
        self.assertFalse(Itinerary.objects.exists())
        approval = self.approve(proposal)
        self.assertEqual(approval.status_code, 200, approval.data)
        rows = self.client.get(reverse('itinerary-list', args=[self.tid])).data['results']
        self.assertEqual(len(rows), 5)
        self.assertEqual((rows[0]['journey_boundary'], rows[-1]['journey_boundary']), ('OUTBOUND', 'INBOUND'))
        rows = [row for row in rows if not row['journey_boundary']]
        self.assertEqual({row['title'] for row in rows}, {self.first.name, self.second.name, self.manual_name})
        self.assertTrue(all(row['local_start_time'] and row['local_end_time'] for row in rows))
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)
        self.assertEqual(validate_schedule(Itinerary.objects.all())['conflicts'], [])
        self.model.assert_not_called()
        self.maps.assert_not_called()

    def test_existing_fixed_itinerary_is_preserved_and_new_rows_use_safe_times_and_orders(self):
        fixed = Itinerary.objects.create(trip_id=self.tid, city=self.tokyo, title='기존 고정 일정', is_fixed=True,
            day_index=1, end_day_index=1, sort_order=1, local_start_time='09:00', local_end_time='11:00',
            start_timezone='Asia/Tokyo', end_timezone='Asia/Tokyo')
        # Use the same serializer as real writes to populate UTC fields.
        from trips.itineraries import ItinerarySerializer
        serializer = ItinerarySerializer(data={'city_id': self.tokyo.pk, 'title': '기존 고정 일정',
            'day_index': 1, 'end_day_index': 1, 'sort_order': 1, 'local_start_time': '09:00', 'local_end_time': '11:00'},
            context={'trip': Trip.objects.get(pk=self.tid), 'check_slot': False})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        values = serializer.validated_data
        Itinerary.objects.filter(pk=fixed.pk).update(start_at=values['start_at'], end_at=values['end_at'])
        response = self.draft()
        self.assertEqual(response.data['proposal']['status'], 'VALIDATED', response.data)
        approval = self.approve(response.data['proposal'])
        self.assertEqual(approval.status_code, 200, approval.data)
        fixed.refresh_from_db()
        self.assertTrue(fixed.is_fixed)
        self.assertEqual((fixed.sort_order, fixed.local_start_time.strftime('%H:%M'), fixed.local_end_time.strftime('%H:%M')), (2, '09:00', '11:00'))
        self.assertEqual(Itinerary.objects.count(), 6)
        self.assertEqual(validate_schedule(Itinerary.objects.all())['conflicts'], [])

    def test_chat_manual_place_keeps_requested_day_and_lunch_time(self):
        self.session.conditions = {'pace': 'BALANCED', 'places': [{'query': self.manual_name, 'day_index': 2, 'meal': 'LUNCH'}]}
        self.session.save(update_fields=['conditions'])
        response = self.draft()
        self.assertEqual(response.data['proposal']['status'], 'VALIDATED', response.data)
        manual = next(change for change in response.data['proposal']['candidates'][0]['changes'] if change.get('manual_place'))
        self.assertEqual(manual['day_index'], 2)
        self.assertGreaterEqual(manual['start'], '11:30')
        self.assertLessEqual(manual['end'], '14:00')

    def test_packed_future_day_still_gets_real_untimed_rows_instead_of_just_a_notice(self):
        Trip.objects.filter(pk=self.tid).update(duration_days=1)
        from trips.itineraries import ItinerarySerializer
        trip = Trip.objects.get(pk=self.tid)
        serializer = ItinerarySerializer(data={'city_id': self.tokyo.pk, 'title': '기존 종일 일정',
            'day_index': 1, 'end_day_index': 1, 'sort_order': 1, 'local_start_time': '08:00', 'local_end_time': '22:00'},
            context={'trip': trip})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save(trip=trip, is_fixed=True)
        response = self.draft()
        self.assertEqual(response.data['proposal']['status'], 'VALIDATED', response.data)
        changes = response.data['proposal']['candidates'][0]['changes']
        self.assertEqual(len(changes), 3)
        self.assertTrue(all(change['start'] is None for change in changes))
        self.assertEqual(self.approve(response.data['proposal']).status_code, 200)
        self.assertEqual(Itinerary.objects.count(), 6)

    def test_replan_does_not_put_chat_places_on_past_days(self):
        Trip.objects.filter(pk=self.tid).update(start_date=timezone.localdate() - timedelta(days=1))
        response = self.draft(purpose='REPLAN')
        self.assertEqual(response.data['proposal']['status'], 'VALIDATED', response.data)
        changes = response.data['proposal']['candidates'][0]['changes']
        self.assertEqual(len(changes), 3)
        self.assertTrue(all(change['day_index'] >= 2 for change in changes))

    def test_regeneration_after_saving_does_not_duplicate_chat_places_or_call_the_model(self):
        proposal = self.draft().data['proposal']
        self.assertEqual(self.approve(proposal).status_code, 200)
        response = self.client.post(reverse('ai-consult-draft', args=[self.session.pk]),
            {'expected_revision': 0, 'expected_plan_version': 2}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Itinerary.objects.count(), 5)
        self.assertEqual(response.data['proposal']['candidates'][0]['issues'], ['CHAT_NO_NEW_PLACES'])
        self.model.assert_not_called()

    def candidate_names(self, proposal):
        names = dict(Destination.objects.values_list('pk', 'name'))
        return [change['manual_place']['name'] if change.get('manual_place') else names[change['destination_id']]
                for change in proposal['candidates'][0]['changes'] if change['action'] == 'ADD']

    def test_new_chat_recommendations_accumulate_in_rebuilt_draft_and_saved_itinerary(self):
        first = self.draft().data['proposal']
        old_names = {self.first.name, self.second.name, self.manual_name}
        self.assertEqual(set(self.candidate_names(first)), old_names)
        ChatMessage.objects.create(session=self.session, sequence=2, role='ASSISTANT',
            content=f'문화 여행으로 [[합성 역사 박물관]], [[합성 문화관]], [[{self.manual_name}]]도 추천해요.')
        response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        combined = response.data['proposal']
        self.assertEqual(combined['status'], 'VALIDATED')
        self.assertEqual(set(self.candidate_names(combined)), old_names | {'합성 역사 박물관', '합성 문화관'})
        self.assertEqual(len(self.candidate_names(combined)), 5)
        self.assertFalse(Itinerary.objects.exists())
        repeated = self.draft().data['proposal']
        self.assertEqual(len(self.candidate_names(repeated)), 5)
        self.assertEqual(self.approve(repeated).status_code, 200)
        saved = self.client.get(reverse('itinerary-list', args=[self.tid])).data['results']
        self.assertEqual(len(saved), 7)
        saved = [row for row in saved if not row['journey_boundary']]
        self.assertEqual({row['title'] for row in saved}, old_names | {'합성 역사 박물관', '합성 문화관'})
        self.assertEqual(len(saved), 5)
        self.assertEqual(validate_schedule(Itinerary.objects.all())['conflicts'], [])
        self.model.assert_not_called()
        self.maps.assert_not_called()

    def test_saved_chat_places_remain_and_only_new_recommendations_are_added(self):
        original = self.draft().data['proposal']
        self.assertEqual(self.approve(original).status_code, 200)
        before = list(Itinerary.objects.order_by('pk').values())
        ChatMessage.objects.create(session=self.session, sequence=2, role='ASSISTANT',
            content=f'[[{self.first.name}]], [[합성 역사 박물관]], [[합성 문화관]]도 좋아요.')
        response = self.client.post(reverse('ai-consult-draft', args=[self.session.pk]),
            {'expected_revision': 0, 'expected_plan_version': 2}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        proposal = response.data['proposal']
        self.assertEqual(proposal['status'], 'VALIDATED')
        self.assertEqual(set(self.candidate_names(proposal)), {'합성 역사 박물관', '합성 문화관'})
        self.assertEqual(list(Itinerary.objects.order_by('pk').values()), before)
        approval = self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal['id']]),
            {'selected_key': '1', 'expected_plan_version': 2}, format='json')
        self.assertEqual(approval.status_code, 200, approval.data)
        self.assertEqual(Itinerary.objects.count(), 7)
        self.assertEqual(validate_schedule(Itinerary.objects.all())['conflicts'], [])
