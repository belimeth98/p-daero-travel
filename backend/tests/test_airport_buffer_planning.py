from datetime import time, timedelta
import json
from unittest.mock import patch

from django.urls import reverse

from assistant.models import AIProposal, ChatMessage, ChatSession
from trips.models import Itinerary, Trip
from trips.travel_validation import validate_trip_schedule

from .test_trips import TripApiTestCase


class AirportBufferPlanningTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch('assistant.proposals.request_reply', side_effect=AssertionError('No live AI')))
        self.enterContext(patch('integrations.adapters.domestic.common.JsonClient.request', side_effect=AssertionError('No live provider')))

    def prepare(self, *, overnight=True, arrival_hour=9, arrival=120, departure=180):
        trip = self.create_trip(city_ids=[self.tokyo.pk], departure_city_id=self.seoul.pk)
        self.tid = trip['id']
        self.outbound = self.flight(outbound=True, day=1, end_day=2 if overnight else 1,
            start='23:00' if overnight else '04:00', end=f'{arrival_hour:02}:00')
        self.inbound = self.flight(outbound=False, day=3, end_day=3, start='19:00', end='21:15')
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid, conditions={
            'pace': 'BALANCED', 'arrival_buffer_minutes': arrival, 'departure_buffer_minutes': departure,
            'places': [{'query': '합성 도착일 관광', 'day_index': 2 if overnight else 1},
                       {'query': '합성 귀국일 관광', 'day_index': 3}]})
        ChatMessage.objects.create(session=self.session, sequence=1, role='ASSISTANT',
                                   content='[[합성 도착일 관광]]과 [[합성 귀국일 관광]]을 추천해요.')

    def flight(self, *, outbound, day, end_day, start, end):
        origin, destination = (self.seoul, self.tokyo) if outbound else (self.tokyo, self.seoul)
        response = self.client.post(reverse('trip-flight-list', args=[self.tid]), {
            'city_id': origin.pk, 'arrival_city_id': destination.pk, 'departure_airport': 'QA 출발 공항',
            'arrival_airport': 'QA 도착 공항', 'day_index': day, 'end_day_index': end_day, 'sort_order': 1,
            'local_start_time': start, 'local_end_time': end,
            'expected_plan_version': Trip.objects.get(pk=self.tid).plan_version}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def draft(self):
        self.session.refresh_from_db()
        response = self.client.post(reverse('ai-consult-draft', args=[self.session.pk]), {
            'expected_revision': self.session.conditions_revision, 'expected_plan_version': 3}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data['proposal']

    def approve(self, proposal, **extra):
        return self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal['id']]), {
            'selected_key': '1', 'expected_plan_version': 3, **extra}, format='json')

    def update(self, **values):
        self.session.refresh_from_db()
        return self.client.patch(reverse('ai-consult-conditions', args=[self.session.pk]), {
            'expected_revision': self.session.conditions_revision, **values}, format='json')

    def test_overnight_arrival_gets_two_hours_before_tour_and_saves(self):
        self.prepare()
        proposal = self.draft()
        self.assertEqual(proposal['status'], 'VALIDATED')
        arriving = next(row for row in proposal['candidates'][0]['changes'] if row['manual_place']['name'] == '합성 도착일 관광')
        self.assertEqual((arriving['day_index'], arriving['start']), (2, '11:00'))
        self.assertEqual(self.approve(proposal).status_code, 200)
        self.assertEqual(validate_trip_schedule(Trip.objects.get(pk=self.tid))['conflicts'], [])

    def test_user_edit_cannot_remove_arrival_buffer_or_departure_buffer(self):
        for name, day, start, end in [('合成', 2, '09:00', '10:00'), ('departure', 3, '16:30', '17:30')]:
            with self.subTest(side=name):
                self.prepare()
                proposal = self.draft()
                index = next(index for index, row in enumerate(proposal['candidates'][0]['changes']) if row['day_index'] == day)
                response = self.approve(proposal, edits=[{'index': index, 'day_index': day,
                    'sort_order': proposal['candidates'][0]['changes'][index]['sort_order'], 'start': start, 'end': end}])
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn('INSUFFICIENT_AIRPORT_BUFFER', str(response.data))
                self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 3)
                self.assertFalse(Itinerary.objects.filter(trip_id=self.tid, kind='VISIT').exists())

    def test_custom_buffers_are_saved_with_proposal_and_used_by_saved_report(self):
        self.prepare()
        response = self.update(arrival_buffer_minutes=30, departure_buffer_minutes=90)
        self.assertEqual(response.status_code, 200, response.data)
        proposal = self.draft()
        self.assertEqual(proposal['constraints']['arrival_buffer_minutes'], 30)
        self.assertEqual(proposal['constraints']['departure_buffer_minutes'], 90)
        row = next(row for row in proposal['candidates'][0]['changes'] if row['day_index'] == 2)
        self.assertEqual(row['start'], '09:30')
        self.assertEqual(self.approve(proposal).status_code, 200)
        self.assertEqual(validate_trip_schedule(Trip.objects.get(pk=self.tid))['conflicts'], [])
        # Unsaved consultation changes do not retroactively change the approved plan's policy.
        self.assertEqual(self.update(arrival_buffer_minutes=240).status_code, 200)
        self.assertEqual(validate_trip_schedule(Trip.objects.get(pk=self.tid))['conflicts'], [])

    def test_invalid_buffer_input_leaves_conditions_untouched(self):
        self.prepare()
        for value in (-1, 721, 1.5, 'invalid'):
            response = self.update(arrival_buffer_minutes=value)
            self.assertEqual(response.status_code, 400, response.data)
        self.session.refresh_from_db()
        self.assertEqual(self.session.conditions_revision, 0)
        self.assertEqual(self.session.conditions['arrival_buffer_minutes'], 120)

    def test_legacy_approved_plan_does_not_acquire_new_buffers_until_regenerated(self):
        self.prepare(arrival=0, departure=0)
        proposal = self.draft()
        self.assertEqual(self.approve(proposal).status_code, 200)
        stored = AIProposal.objects.get(pk=proposal['id'])
        constraints = dict(stored.constraints)
        constraints.pop('arrival_buffer_minutes')
        constraints.pop('departure_buffer_minutes')
        AIProposal.objects.filter(pk=stored.pk).update(constraints=constraints)
        self.assertEqual(validate_trip_schedule(Trip.objects.get(pk=self.tid))['conflicts'], [])

    def test_chat_keeps_custom_buffer_settings(self):
        self.prepare(arrival=75, departure=150)
        reply = json.dumps({'reply': '조건을 유지할게요.', 'conditions': {'pace': 'BALANCED', 'places': [], 'notes': []}})
        with patch('assistant.consult.request_reply', return_value=reply):
            response = self.client.post(reverse('ai-consult-message', args=[self.session.pk]), {'content': '사진도 찍고 싶어'}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['conditions']['arrival_buffer_minutes'], 75)
        self.assertEqual(response.data['conditions']['departure_buffer_minutes'], 150)

    def test_legacy_conditions_receive_default_values_without_schema_migration(self):
        self.prepare()
        self.session.conditions = {'pace': 'BALANCED'}
        self.session.save(update_fields=['conditions'])
        response = self.client.get(reverse('ai-consult-conditions', args=[self.session.pk]))
        self.assertEqual(response.data['arrival_buffer_minutes'], 120)
        self.assertEqual(response.data['departure_buffer_minutes'], 180)

    def test_200_airport_buffer_combinations(self):
        checked = approved = rejected = 0
        for overnight in (False, True):
            for arrival_hour in (6, 9, 12, 15, 18):
                for arrival in (0, 30, 90, 120, 240):
                    for departure in (0, 90, 180, 300):
                        with self.subTest(overnight=overnight, at=arrival_hour, arrival=arrival, departure=departure):
                            self.prepare(overnight=overnight, arrival_hour=arrival_hour, arrival=arrival, departure=departure)
                            proposal = self.draft()
                            checked += 1
                            earliest = max(9, arrival_hour + (arrival if overnight else max(30, arrival)) / 60)
                            if earliest + 1 > 18:
                                rejected += 1
                                self.assertEqual(proposal['status'], 'REJECTED', proposal)
                                continue
                            self.assertEqual(proposal['status'], 'VALIDATED', proposal)
                            response = self.approve(proposal)
                            self.assertEqual(response.status_code, 200, response.data)
                            approved += 1
                            flights = list(Itinerary.objects.filter(trip_id=self.tid, kind='FLIGHT').order_by('start_at'))
                            for visit in Itinerary.objects.filter(trip_id=self.tid, kind='VISIT'):
                                self.assertIsNotNone(visit.start_at)
                                self.assertGreaterEqual(visit.start_at, flights[0].end_at + timedelta(minutes=arrival))
                                self.assertLessEqual(visit.end_at, flights[1].start_at - timedelta(minutes=departure))
                            self.assertEqual(validate_trip_schedule(Trip.objects.get(pk=self.tid))['conflicts'], [])
        self.assertEqual(checked, 200)
        print(f'Airport buffer combinations verified: {checked}; approved={approved}; no-slot rejected={rejected}')
