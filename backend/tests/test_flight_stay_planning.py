from datetime import time, timedelta
from unittest.mock import patch

from django.urls import reverse

from assistant.models import AIProposal, ChatMessage, ChatSession
from trips.models import Itinerary, Trip
from trips.travel_validation import validate_trip_schedule

from .test_trips import TripApiTestCase


class FlightStayPlanningTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch('assistant.proposals.request_reply', side_effect=AssertionError('No live AI')))
        self.enterContext(patch('integrations.adapters.domestic.common.JsonClient.request', side_effect=AssertionError('No live lookup')))

    def scenario(self, *, return_hour=11, return_minute=0, arrival_hour=10, required=True):
        trip = self.create_trip(city_ids=[self.tokyo.pk], departure_city_id=self.seoul.pk)
        self.tid = trip['id']
        self.flight(outbound=True, day=1, start=time(arrival_hour - 2), end=time(arrival_hour))
        self.inbound = self.flight(outbound=False, day=3, start=time(return_hour, return_minute),
                                   end=time(return_hour + 2, return_minute))
        names = ['합성 도쿄 명소'] if required else [f'합성 도쿄 명소{i}' for i in range(6)]
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid, conditions={
            'pace': 'BALANCED', 'arrival_buffer_minutes': 0, 'departure_buffer_minutes': 0,
            'places': [{'query': names[0], 'day_index': 3}] if required else []})
        ChatMessage.objects.create(session=self.session, role='ASSISTANT', sequence=1,
                                   content=' '.join(f'[[{name}]]' for name in names))
        response = self.client.post(reverse('ai-consult-draft', args=[self.session.pk]), {
            'expected_revision': 0, 'expected_plan_version': 3}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data['proposal']

    def flight(self, *, outbound, day, start, end):
        departure, arrival = (self.seoul, self.tokyo) if outbound else (self.tokyo, self.seoul)
        response = self.client.post(reverse('trip-flight-list', args=[self.tid]), {
            'city_id': departure.pk, 'arrival_city_id': arrival.pk, 'departure_airport': 'ICN' if outbound else 'NRT',
            'arrival_airport': 'NRT' if outbound else 'ICN', 'day_index': day, 'end_day_index': day,
            'sort_order': 1, 'local_start_time': start.isoformat(), 'local_end_time': end.isoformat(),
            'expected_plan_version': Trip.objects.get(pk=self.tid).plan_version}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def approve(self, proposal, **extra):
        return self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal['id']]), {
            'expected_plan_version': 3, 'selected_key': '1', **extra}, format='json')

    def test_morning_visit_is_saved_before_return_without_changing_booked_flight(self):
        proposal = self.scenario()
        change = proposal['candidates'][0]['changes'][0]
        self.assertEqual((change['start'], change['end']), ('09:00', '10:00'))
        flight = Itinerary.objects.get(pk=self.inbound['itinerary_id'])
        unchanged = (flight.start_at, flight.end_at, flight.is_fixed, flight.flight.pk)
        response = self.approve(proposal)
        self.assertEqual(response.status_code, 200, response.data)
        flight.refresh_from_db()
        self.assertEqual((flight.start_at, flight.end_at, flight.is_fixed, flight.flight.pk), unchanged)
        last_day = list(Itinerary.objects.filter(trip_id=self.tid, day_index=3))
        self.assertEqual([item.kind for item in last_day], ['VISIT', 'FLIGHT'])
        self.assertLessEqual(last_day[0].end_at, flight.start_at)
        self.assertEqual(validate_trip_schedule(Trip.objects.get(pk=self.tid))['conflicts'], [])

    def test_evening_return_keeps_last_day_visit_timed(self):
        proposal = self.scenario(return_hour=19)
        change = proposal['candidates'][0]['changes'][0]
        self.assertEqual((change['day_index'], change['start'], change['end']), (3, '09:00', '10:00'))
        self.assertEqual(self.approve(proposal).status_code, 200)

    def test_existing_same_day_arrival_planning_buffer_is_preserved(self):
        proposal = self.scenario(return_hour=19, required=False)
        self.assertEqual(self.approve(proposal).status_code, 200)
        outbound = Itinerary.objects.get(trip_id=self.tid, kind='FLIGHT', day_index=1)
        visits = list(Itinerary.objects.filter(trip_id=self.tid, kind='VISIT', day_index=1))
        self.assertTrue(visits)
        self.assertTrue(all(visit.start_at >= outbound.end_at + timedelta(minutes=30) for visit in visits))

    def test_no_available_last_day_time_rejects_instead_of_saving_untimed_visit(self):
        proposal = self.scenario(return_hour=8)
        self.assertEqual(proposal['status'], 'REJECTED')
        self.assertEqual(proposal['candidates'][0]['changes'], [])
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid, kind='VISIT').exists())

    def test_user_edit_after_return_is_rejected_atomically(self):
        proposal = self.scenario()
        response = self.approve(proposal, edits=[{'index': 0, 'day_index': 3, 'sort_order': 2,
                                                 'start': '14:00', 'end': '15:00'}])
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn('OUTSIDE_FLIGHT_STAY', str(response.data))
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 3)
        self.assertEqual(Itinerary.objects.filter(trip_id=self.tid).count(), 2)

    def test_untimed_user_edit_cannot_hide_invalid_flight_day(self):
        proposal = self.scenario()
        response = self.approve(proposal, edits=[{'index': 0, 'day_index': 3, 'sort_order': 2,
                                                 'start': None, 'end': None}])
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn('FLIGHT_TIME_REQUIRED', str(response.data))

    def test_preexisting_bad_draft_cannot_be_approved(self):
        proposal = self.scenario()
        proposal['candidates'][0]['changes'][0].update(start='14:00', end='15:00')
        AIProposal.objects.filter(pk=proposal['id']).update(candidates=proposal['candidates'])
        self.assertEqual(self.approve(proposal).status_code, 409)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 3)

    def test_schedule_report_identifies_an_existing_visit_after_return(self):
        self.scenario()
        response = self.client.post(reverse('itinerary-list', args=[self.tid]), {
            'expected_plan_version': 3, 'city_id': self.tokyo.pk, 'day_index': 3, 'sort_order': 2,
            'title': '기존 잘못된 방문', 'local_start_time': '14:00', 'local_end_time': '15:00'}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        report = validate_trip_schedule(Trip.objects.get(pk=self.tid))
        self.assertIn('OUTSIDE_FLIGHT_STAY', [row['code'] for row in report['conflicts']])

    def test_200_flight_combinations_generate_and_save_only_visits_inside_stay(self):
        checked, approved, rejected = 0, 0, 0
        for arrival in (9, 11, 14, 17, 20):
            for departure in range(8, 18):
                for minute in (0, 30):
                    for required in (False, True):
                        with self.subTest(arrival=arrival, return_at=f'{departure}:{minute:02}', required=required):
                            proposal = self.scenario(return_hour=departure, return_minute=minute,
                                                     arrival_hour=arrival, required=required)
                            checked += 1
                            if proposal['status'] == 'REJECTED':
                                rejected += 1
                                self.assertTrue(required and departure < 10)
                                continue
                            response = self.approve(proposal)
                            self.assertEqual(response.status_code, 200, response.data)
                            approved += 1
                            flights = Itinerary.objects.filter(trip_id=self.tid, kind='FLIGHT').order_by('start_at')
                            landed, leaving = flights[0].end_at, flights[1].start_at
                            for visit in Itinerary.objects.filter(trip_id=self.tid, kind='VISIT'):
                                self.assertIsNotNone(visit.start_at)
                                self.assertGreaterEqual(visit.start_at, landed)
                                self.assertLessEqual(visit.end_at, leaving)
        self.assertEqual(checked, 200)
        self.assertEqual((approved, rejected), (180, 20))
        print(f'Flight combinations verified: {checked}; approved={approved}; no-slot rejected={rejected}')
