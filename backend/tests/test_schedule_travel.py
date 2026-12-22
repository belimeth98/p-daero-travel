from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

from django.urls import reverse
from django.utils import timezone

from assistant.approval import approve_proposal
from assistant.models import AIProposal
from assistant.proposal_schema import Constraints
from assistant.proposals import evaluate_candidate
from destinations.models import Destination
from integrations.adapters.domestic.road import ROAD_POLICIES
from integrations.policies import ProviderPolicy
from transport.models import RouteSegment
from trips.models import Itinerary, Trip
from trips.travel_validation import validate_trip_schedule

from .test_route_search import failed, route_option, successful, transport_stub
from .test_trips import TripApiTestCase


NOW = datetime(2027, 1, 4, tzinfo=UTC)
START = datetime(2027, 1, 5, tzinfo=UTC)


class ScheduleTravelTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip_data = self.create_trip(allowed_modes=['TRANSIT'])
        self.trip = Trip.objects.get(pk=self.trip_data['id'])
        self.places = [Destination.objects.create(provider='TOURAPI', external_id=f'synthetic-{i}',
                       city=self.seoul, name=f'합성 장소 {i}', latitude=37.5 + i / 100, longitude=127)
                       for i in (1, 2)]
        self.start = self.item(1, 0, 60, self.places[0])
        self.end = self.item(2, 90, 150, self.places[1])
        self.url = reverse('itinerary-validation', args=[self.trip.pk])

    def item(self, order, begin, finish, place=None, **updates):
        start, end = START + timedelta(minutes=begin), START + timedelta(minutes=finish)
        return Itinerary.objects.create(trip=self.trip, city=self.seoul, destination=place,
            title=f'합성 일정 {order}', kind='VISIT', day_index=1, end_day_index=1, sort_order=order,
            start_at=start, end_at=end, start_timezone='Asia/Seoul', end_timezone='Asia/Seoul',
            local_start_time=(start + timedelta(hours=9)).time(),
            local_end_time=(end + timedelta(hours=9)).time(), **updates)

    def segment(self, **updates):
        values = dict(from_itinerary=self.start, to_itinerary=self.end, provider='TAGO', mode='RAIL',
            status='VALID', duration_sec=600, time_type='SCHEDULED', party_size_snapshot=1,
            query_fingerprint='synthetic', fetched_at=NOW,
            schedule_snapshot={'departure_at': (START + timedelta(minutes=65)).isoformat(),
                               'arrival_at': (START + timedelta(minutes=75)).isoformat()})
        values.update(updates)
        return RouteSegment.objects.create(**values)

    def report(self, **kwargs):
        kwargs.setdefault('now', NOW)
        return validate_trip_schedule(self.trip, **kwargs)

    def test_saved_timetable_includes_waiting_but_does_not_invent_station_access_time(self):
        self.trip.allowed_modes = ['RAIL']
        self.segment(schedule_snapshot={'departure_at': (START + timedelta(minutes=70)).isoformat(),
                                        'arrival_at': self.end.start_at.isoformat()})
        row = self.report()['travel'][0]
        self.assertEqual((row['status'], row['required_sec'], row['available_sec']), ('UNVERIFIED', 1800, 1800))

    def test_missed_selected_departure_is_infeasible_even_when_duration_fits(self):
        self.trip.allowed_modes = ['RAIL']
        self.segment(schedule_snapshot={'departure_at': (START + timedelta(minutes=55)).isoformat(),
                                        'arrival_at': (START + timedelta(minutes=65)).isoformat()})
        report = self.report()
        self.assertEqual(report['travel'][0]['reason'], 'MISSED_DEPARTURE')
        self.assertEqual(report['conflicts'][0]['code'], 'TRAVEL_TIME_INFEASIBLE')

    def test_stale_expired_and_restricted_durations_are_never_used(self):
        self.trip.allowed_modes = ['RAIL', 'TRANSIT']
        segment = self.segment(status='STALE')
        for values in ({'status': 'STALE'}, {'status': 'VALID', 'expires_at': NOW - timedelta(seconds=1)},
                       {'status': 'VALID', 'expires_at': None, 'provider': 'KAKAO_TRANSIT'}):
            for key, value in values.items():
                setattr(segment, key, value)
            segment.save()
            row = self.report()['travel'][0]
            self.assertEqual(row['status'], 'UNVERIFIED')
            self.assertNotIn('required_sec', row)

    def test_display_only_provider_is_not_called_or_used_for_comparison(self):
        transport = transport_stub({}, {'ODSAY': ROAD_POLICIES['ODSAY']})
        row = self.report(transport=transport)['travel'][0]
        self.assertEqual((row['status'], row['reason']), ('UNVERIFIED', 'POLICY_RESTRICTED'))
        transport.search.assert_not_called()

    def test_lookup_failure_empty_result_and_success_remain_distinct(self):
        policy = ProviderPolicy(calculation_fields=frozenset({'duration_sec'}))
        transport = transport_stub({}, {'ODSAY': policy})
        transport.search.side_effect = None
        for response, status in ((failed('AUTH_ERROR'), 'LOOKUP_FAILED'),
                                  (successful([]), 'UNVERIFIED')):
            transport.search.return_value = response
            report = self.report(transport=transport)
            self.assertEqual(report['travel'][0]['status'], status)
            self.assertEqual(report['conflicts'], [])
        transport.search.side_effect = lambda _, query: successful([
            route_option(query, 'synthetic', mode='TRANSIT', seconds=1800, has_schedule=False, waiting=True)])
        self.assertEqual(self.report(transport=transport)['travel'][0]['status'], 'FEASIBLE')
        transport.search.side_effect = lambda _, query: successful([
            route_option(query, 'synthetic', mode='TRANSIT', seconds=1801, has_schedule=False, waiting=True)])
        self.assertEqual(self.report(transport=transport)['travel'][0]['status'], 'INFEASIBLE')
        self.assertFalse(RouteSegment.objects.exists())

    def test_missing_place_time_same_place_cancelled_and_past_pairs(self):
        self.end.destination = None; self.end.save()
        self.assertEqual(self.report()['travel'][0]['reason'], 'LOCATION_UNVERIFIED')
        self.end.start_at = self.end.end_at = None; self.end.save()
        self.assertEqual(self.report()['travel'][0]['reason'], 'TIME_MISSING')
        self.end.start_at = START + timedelta(minutes=90)
        self.end.end_at = START + timedelta(minutes=150)
        self.end.destination = self.start.destination; self.end.save()
        self.assertEqual(self.report()['travel'][0]['reason'], 'SAME_PLACE')
        self.assertEqual(self.report(now=START + timedelta(days=1))['travel'][0]['status'], 'NOT_REQUIRED')
        self.end.status = 'CANCELLED'; self.end.save()
        self.assertEqual(self.report()['travel'], [])

    def test_filtered_validation_keeps_actual_adjacency_and_owner_scope(self):
        third = self.item(3, 180, 210)
        with patch('trips.travel_validation.timezone.now', return_value=NOW):
            response = self.client.post(self.url, {'itinerary_ids': [self.start.pk, third.pk]}, format='json')
        self.assertEqual(response.status_code, 200)
        pairs = {(row['from_itinerary_id'], row['to_itinerary_id']) for row in response.data['travel']}
        self.assertEqual(pairs, {(self.start.pk, self.end.pk), (self.end.pk, third.pk)})
        self.client.force_login(self.other)
        with patch('trips.travel_validation.DomesticTransport') as transport:
            self.assertEqual(self.client.post(self.url, {}, format='json').status_code, 404)
            transport.assert_not_called()

    def test_approval_rechecks_edited_times_and_rolls_back_on_insufficient_travel_time(self):
        self.trip.allowed_modes = ['RAIL']; self.trip.save()
        self.segment()
        changes = [{'action': 'MOVE', 'itinerary_id': self.end.pk, 'day_index': 1, 'sort_order': 2,
                    'start': '10:05', 'end': '11:00'}]
        proposal = AIProposal.objects.create(trip=self.trip, request_type='REPLAN', base_plan_version=1,
            constraints={}, candidates=[{'key': '1', 'changes': changes, 'selectable': True}],
            expires_at=timezone.now() + timedelta(minutes=30), status='VALIDATED')
        response = self.client.post(reverse('ai-proposal-approval', args=[self.trip.pk, proposal.pk]),
            {'expected_plan_version': 1, 'selected_key': '1'}, format='json')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['error']['code'], 'SCHEDULE_VALIDATION_FAILED')
        self.trip.refresh_from_db(); proposal.refresh_from_db(); self.end.refresh_from_db()
        self.assertEqual((self.trip.plan_version, proposal.status, self.end.start_at),
                         (1, 'VALIDATED', START + timedelta(minutes=90)))

    def test_approval_and_manual_arrangement_both_call_travel_validation(self):
        from assistant.models import ChatSession
        session = ChatSession.objects.create(user=self.user, trip=self.trip)
        report = {'conflicts': [{'code': 'TRAVEL_TIME_INFEASIBLE', 'itinerary_ids': [self.start.pk, self.end.pk]}],
                  'warnings': [], 'travel': []}
        with patch('assistant.approval.validate_trip_schedule', return_value=report):
            response = self.client.post(reverse('ai-consult-arrange', args=[session.pk]), {
                'expected_plan_version': 1, 'edits': [{'itinerary_id': self.end.pk, 'day_index': 1,
                    'sort_order': 2, 'start': '11:00', 'end': '12:00'}]}, format='json')
        self.assertEqual(response.status_code, 400, response.data)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.plan_version, 1)

    def test_past_fixed_and_visited_items_cannot_be_moved_without_a_replan_cutoff(self):
        changes = [{'action': 'MOVE', 'itinerary_id': self.start.pk, 'day_index': 2,
                    'sort_order': 1, 'start': '11:00', 'end': '12:00'}]
        for values, now in (({}, START + timedelta(hours=3)), ({'is_fixed': True}, NOW),
                            ({'is_fixed': False, 'status': 'VISITED'}, NOW)):
            for key, value in values.items():
                setattr(self.start, key, value)
            self.start.save()
            with patch('assistant.proposals.timezone.now', return_value=now):
                candidate = evaluate_candidate(self.trip, Constraints(), changes)
            self.assertIn('ITINERARY_PROTECTED', candidate.issues)

    def test_new_or_moved_time_in_the_past_is_rejected_even_without_not_before(self):
        changes = [{'action': 'ADD', 'destination_id': self.places[0].pk, 'day_index': 1,
                    'sort_order': 3, 'start': '08:00', 'end': '08:30'}]
        with patch('assistant.proposals.timezone.now', return_value=START):
            candidate = evaluate_candidate(self.trip, Constraints(), changes)
        self.assertIn('BEFORE_ALLOWED_TIME', candidate.issues)

    def test_live_lookup_budget_leaves_remaining_pairs_unverified(self):
        for order in range(3, 7):
            self.item(order, order * 90, order * 90 + 30, self.places[(order - 1) % 2])
        policy = ProviderPolicy(calculation_fields=frozenset({'duration_sec'}))
        transport = transport_stub({}, {'ODSAY': policy})
        transport.search.side_effect = lambda _, query: successful([
            route_option(query, 'synthetic', mode='TRANSIT', seconds=100, has_schedule=False, waiting=True)])
        report = self.report(transport=transport)
        self.assertEqual(transport.search.call_count, 4)
        self.assertEqual([row['status'] for row in report['travel']], ['FEASIBLE'] * 4 + ['UNVERIFIED'])

    def test_concurrent_plan_change_during_lookup_prevents_approval_write(self):
        changes = [{'action': 'MOVE', 'itinerary_id': self.end.pk, 'day_index': 1,
                    'sort_order': 2, 'start': '12:00', 'end': '13:00'}]
        proposal = AIProposal.objects.create(trip=self.trip, request_type='REPLAN', base_plan_version=1,
            constraints={}, candidates=[{'key': '1', 'changes': changes, 'selectable': True}],
            expires_at=timezone.now() + timedelta(minutes=30), status='VALIDATED')
        policy = ProviderPolicy(calculation_fields=frozenset({'duration_sec'}))
        transport = transport_stub({}, {'ODSAY': policy})
        def concurrent(_, query):
            Trip.objects.filter(pk=self.trip.pk).update(plan_version=2)
            return successful([route_option(query, 'synthetic', mode='TRANSIT', seconds=100,
                                            has_schedule=False, waiting=True)])
        transport.search.side_effect = concurrent
        with patch('trips.travel_validation.DomesticTransport', return_value=transport):
            response = self.client.post(reverse('ai-proposal-approval', args=[self.trip.pk, proposal.pk]),
                {'expected_plan_version': 1, 'selected_key': '1'}, format='json')
        self.assertEqual(response.status_code, 409)
        self.end.refresh_from_db(); proposal.refresh_from_db()
        self.assertEqual((self.end.start_at, proposal.status), (START + timedelta(minutes=90), 'VALIDATED'))
