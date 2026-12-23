from datetime import timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.urls import reverse
from django.utils import timezone

from assistant.models import AIProposal
from destinations.models import Destination
from transport.segments import active_pairs
from trips.journey_boundaries import NOTES, ensure_journey_boundaries
from trips.models import FlightSchedule, Itinerary, Trip
from trips.versioning import PlanConflict

from .test_trips import TripApiTestCase


class JourneyBoundaryTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip(city_ids=[self.tokyo.pk], departure_city_id=self.seoul.pk)
        self.tid = self.trip['id']
        self.place = Destination.objects.create(provider='WIKIDATA', external_id='Q990101', city=self.tokyo,
                                                name='합성 관광지', category_code='ATTRACTION')

    def proposal(self, *, day=1, order=1, version=1):
        return AIProposal.objects.create(trip_id=self.tid, request_type='GENERATE', base_plan_version=version,
            status='VALIDATED', expires_at=timezone.now() + timedelta(minutes=30), constraints={},
            candidates=[{'key': '1', 'selectable': True, 'issues': [], 'warnings': [], 'changes': [
                {'action': 'ADD', 'destination_id': self.place.pk, 'day_index': day,
                 'sort_order': order, 'start': '10:00', 'end': '11:00'}]}])

    def approve(self, proposal, version=1):
        return self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal.pk]),
                                 {'expected_plan_version': version, 'selected_key': '1'}, format='json')

    def rows(self):
        return self.client.get(reverse('itinerary-list', args=[self.tid])).data['results']

    def test_approval_stores_untimed_edges_with_real_calendar_rows_and_history(self):
        proposal = self.proposal()
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())
        response = self.approve(proposal)
        self.assertEqual(response.status_code, 200, response.data)
        rows = self.rows()
        self.assertEqual([row['title'] for row in rows], ['출국', self.place.name, '입국'])
        self.assertEqual([row['day_index'] for row in rows], [1, 1, 3])
        self.assertEqual([row['journey_boundary'] for row in rows], ['OUTBOUND', None, 'INBOUND'])
        for row in (rows[0], rows[-1]):
            self.assertEqual(row['kind'], 'MOVE')
            self.assertIsNone(row['local_start_time'])
            self.assertIsNone(row['local_end_time'])
            self.assertIsNone(row['flight_id'])
        self.assertFalse(FlightSchedule.objects.exists())
        self.assertEqual(response.data['before_snapshot'], {'items': []})
        self.assertEqual({row['id'] for row in response.data['after_snapshot']['items']}, {row['id'] for row in rows})
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)
        self.assertEqual(active_pairs(Trip.objects.get(pk=self.tid)), set())

    def test_repeated_approval_and_later_draft_do_not_duplicate_and_keep_return_last(self):
        first = self.proposal()
        result = self.approve(first)
        self.assertEqual(self.approve(first).data, result.data)
        ids = {row['id'] for row in self.rows() if row['journey_boundary']}
        second = self.proposal(day=3, order=2, version=2)
        result = self.approve(second, version=2)
        self.assertEqual(result.status_code, 200, result.data)
        rows = self.rows()
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[-1]['journey_boundary'], 'INBOUND')
        self.assertEqual({row['id'] for row in rows if row['journey_boundary']}, ids)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 3)

    def test_one_day_trip_has_both_edges_and_unique_positive_order(self):
        Trip.objects.filter(pk=self.tid).update(duration_days=1)
        response = self.approve(self.proposal())
        self.assertEqual(response.status_code, 200, response.data)
        rows = self.rows()
        self.assertEqual([row['title'] for row in rows], ['출국', self.place.name, '입국'])
        self.assertEqual([row['sort_order'] for row in rows], [1, 2, 3])

    def test_domestic_and_same_foreign_country_trips_do_not_get_edges(self):
        Trip.objects.filter(pk=self.tid).update(departure_city=self.tokyo)
        self.assertEqual(self.approve(self.proposal()).status_code, 200)
        self.assertEqual(len(self.rows()), 1)
        self.assertFalse(any(row['journey_boundary'] for row in self.rows()))

    def test_existing_real_round_trip_flights_are_kept_without_extra_placeholders(self):
        for day, departure, arrival in [(1, self.seoul, self.tokyo), (3, self.tokyo, self.seoul)]:
            item = Itinerary.objects.create(trip_id=self.tid, city=departure, title='기존 항공 일정', kind='FLIGHT',
                day_index=day, end_day_index=day, sort_order=1, is_fixed=True,
                start_timezone=departure.timezone, end_timezone=arrival.timezone)
            FlightSchedule.objects.create(itinerary=item, arrival_city=arrival,
                                          departure_airport='합성 출발 공항', arrival_airport='합성 도착 공항')
        response = self.approve(self.proposal(order=2))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(self.rows()), 3)
        self.assertFalse(any(row['journey_boundary'] for row in self.rows()))
        self.assertEqual(FlightSchedule.objects.count(), 2)

    def test_existing_departure_only_adds_return(self):
        Itinerary.objects.create(trip_id=self.tid, city=self.tokyo, title='출국 준비', kind='MOVE',
            day_index=1, end_day_index=1, sort_order=1, start_timezone='Asia/Tokyo', end_timezone='Asia/Tokyo')
        response = self.approve(self.proposal(order=2))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(self.rows()), 3)
        self.assertEqual([row['journey_boundary'] for row in self.rows()], [None, None, 'INBOUND'])

    def test_failure_after_boundary_insertion_rolls_back_everything(self):
        proposal = self.proposal()
        def fail(trip):
            ensure_journey_boundaries(trip)
            raise PlanConflict()
        with patch('assistant.approval.ensure_journey_boundaries', side_effect=fail):
            response = self.approve(proposal)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(Itinerary.objects.filter(trip_id=self.tid).exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, 'VALIDATED')

    def test_in_progress_trip_does_not_backfill_past_departure(self):
        today = timezone.localdate(timezone=ZoneInfo('Asia/Tokyo'))
        Trip.objects.filter(pk=self.tid).update(start_date=today - timedelta(days=1))
        response = self.approve(self.proposal(day=3))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([row['journey_boundary'] for row in self.rows()], [None, 'INBOUND'])

    def test_placeholder_is_editable_through_regular_itinerary_api(self):
        self.assertEqual(self.approve(self.proposal()).status_code, 200)
        outbound = self.rows()[0]
        response = self.client.patch(reverse('itinerary-detail', args=[self.tid, outbound['id']]),
            {'expected_plan_version': 2, 'title': '출국 · 항공편 확인하기'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['title'], '출국 · 항공편 확인하기')
        self.assertEqual(response.data['journey_boundary'], 'OUTBOUND')

    def test_a_saved_international_flight_replaces_only_the_matching_placeholder(self):
        self.assertEqual(self.approve(self.proposal()).status_code, 200)
        response = self.client.post(reverse('trip-flight-list', args=[self.tid]), {
            'city_id': self.seoul.pk, 'arrival_city_id': self.tokyo.pk, 'departure_airport': 'ICN',
            'arrival_airport': 'NRT', 'day_index': 1, 'end_day_index': 1, 'sort_order': 9,
            'local_start_time': '06:00', 'local_end_time': '08:30', 'expected_plan_version': 2}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        rows = self.rows()
        self.assertEqual([row['title'] for row in rows], ['ICN → NRT', self.place.name, '입국'])
        self.assertEqual(response.data['sort_order'], rows[0]['sort_order'])
