"""Cross-feature workflow with synthetic LLM/transport responses and real session/CSRF APIs."""
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

from django.urls import reverse
from rest_framework.test import APIClient

from assistant.models import AIProposal, ChatSession
from common.enums import ErrorCode
from destinations.models import Destination
from integrations.adapters.domestic.common import AdapterFailure
from records.models import VisitRecord
from transport.models import RouteSegment
from trips.models import Itinerary, Trip

from .test_route_search import route_option, successful, transport_stub
from .test_trips import TripApiTestCase


class TripWorkflowTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.clock = self.enterContext(patch('django.utils.timezone.now', return_value=datetime(2027, 1, 4, tzinfo=UTC)))
        self.trip = self.create_trip(allowed_modes=['RAIL'], duration_days=3)
        self.tid = self.trip['id']
        self.places = [Destination.objects.create(provider='TOURAPI', external_id=f'synthetic-source-marker-{i}',
                      city=self.seoul, name=name, category_code='CULTURE') for i, name in enumerate(
                      ('합성 수목원', '합성 전시관', '합성 카페'))]
        self.fixed = Itinerary.objects.create(trip_id=self.tid, city=self.seoul, title='합성 고정 일정',
            kind='ACTIVITY', day_index=1, end_day_index=1, sort_order=1, is_fixed=True,
            local_start_time='08:00', local_end_time='09:00', start_timezone='Asia/Seoul', end_timezone='Asia/Seoul',
            start_at=datetime(2027, 1, 4, 23, tzinfo=UTC), end_at=datetime(2027, 1, 5, tzinfo=UTC),
            private_note='private-note-marker')
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        self.client.get('/api/v1/auth/csrf/')
        session = self.write('post', reverse('ai-session-list'), {'trip_id': self.tid}, 201)
        self.sid = session.data['id']
        self.phase = 'GENERATE'
        self.model_calls = []
        self.provider = Mock()
        self.provider.reply.side_effect = self.llm_reply
        self.enterContext(patch('assistant.chat.GmsResponsesAdapter.from_environment', return_value=self.provider))
        self.transport = transport_stub({})
        self.transport.search.side_effect = lambda _, query: successful([
            route_option(query, 'synthetic-train', mode='RAIL', seconds=1800, fare=1200)])
        self.enterContext(patch('transport.search.DomesticTransport', return_value=self.transport))

    def write(self, method, url, body, expected):
        response = getattr(self.client, method)(url, body, format='json',
            HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value)
        self.assertEqual(response.status_code, expected, str(response.data.get('error', {})))
        return response

    def llm_reply(self, messages, **options):
        self.model_calls.append(messages)
        if messages[0]['content'].startswith('Return JSON only:'):
            changes = ([{'action': 'MOVE', 'ref': 'I3', 'day_index': 1, 'sort_order': 3,
                         'start': '15:00', 'end': '16:00'}] if self.phase == 'REPLAN' else [
                {'action': 'ADD', 'ref': f'D{i}', 'day_index': 1, 'sort_order': i + 1,
                 'start': start, 'end': end} for i, start, end in (
                    (1, '10:00', '11:00'), (2, '13:00', '14:00'), (3, '17:00', '18:00'))])
            return json.dumps({'candidates': [{'changes': changes}]})
        return json.dumps({'reply': '조건을 정리했어요. 초안을 만든 뒤 확인하고 반영해 주세요.', 'conditions': {
            'pace': 'BALANCED', 'walk_less': False,
            'places': [{'query': place.name, 'day_index': 1} for place in self.places],
            'notes': ['남은 일정을 늦춰 주세요'] if self.phase == 'REPLAN' else []}}, ensure_ascii=False)

    def consult(self):
        return self.write('post', reverse('ai-consult-message', args=[self.sid]), {
            'content': '합성 수목원, 합성 전시관, 합성 카페를 첫째 날 방문해요.', 'purpose': self.phase}, 201)

    def draft(self):
        revision = ChatSession.objects.get(pk=self.sid).conditions_revision
        return self.write('post', reverse('ai-consult-draft', args=[self.sid]), {
            'expected_revision': revision, 'expected_plan_version': Trip.objects.get(pk=self.tid).plan_version,
            'purpose': self.phase}, 201).data['proposal']

    def approve(self, proposal):
        return self.write('post', reverse('ai-proposal-approval', args=[self.tid, proposal['id']]), {
            'expected_plan_version': Trip.objects.get(pk=self.tid).plan_version,
            'selected_key': next(row['key'] for row in proposal['candidates'] if row['selectable'])}, 200)

    def save_route(self, start, end):
        body = {'from_itinerary_id': start.pk, 'to_itinerary_id': end.pk,
                'expected_plan_version': Trip.objects.get(pk=self.tid).plan_version,
                'query': {'origin': {'name': '합성 출발역', 'location_type': 'STATION', 'provider': 'TAGO', 'external_id': 'A'},
                          'destination': {'name': '합성 도착역', 'location_type': 'STATION', 'provider': 'TAGO', 'external_id': 'B'},
                          'allowed_modes': ['RAIL'], 'departure_at': start.end_at.isoformat()}}
        found = self.write('post', reverse('trip-route-search', args=[self.tid]), body, 200)
        return self.write('put', reverse('trip-route-selection', args=[self.tid]),
            {**body, 'option_id': found.data['options'][0]['option_id']}, 200)

    def test_consult_approve_transport_visit_and_during_trip_replan_preserve_saved_data(self):
        self.consult()
        proposal = self.draft()
        self.assertEqual(Itinerary.objects.filter(trip_id=self.tid).count(), 1)
        self.approve(proposal)
        visits = list(Itinerary.objects.filter(trip_id=self.tid, destination__isnull=False).order_by('sort_order'))
        self.assertEqual([row.destination_id for row in visits], [place.pk for place in self.places])
        self.save_route(visits[0], visits[1])
        self.save_route(visits[1], visits[2])
        self.assertEqual(RouteSegment.objects.filter(from_itinerary__trip_id=self.tid, status='VALID').count(), 2)
        self.clock.return_value = datetime(2027, 1, 5, 3, tzinfo=UTC)
        record = self.write('post', reverse('visits-list', args=[self.tid]), {
            'city_id': self.seoul.pk, 'place_label': '합성 방문 기록', 'destination_id': self.places[0].pk,
            'itinerary_id': visits[0].pk, 'timezone': 'Asia/Seoul', 'visited_at': '2027-01-05T10:30:00+09:00'}, 201)
        version = Trip.objects.get(pk=self.tid).plan_version
        self.assertEqual(self.client.get(reverse('visits-list', args=[self.tid])).data['count'], 1)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, version)
        self.phase = 'REPLAN'
        self.consult()
        replan = self.draft()
        self.assertEqual(replan['request_type'], 'REPLAN')
        self.approve(replan)
        self.fixed.refresh_from_db(); visits[0].refresh_from_db(); visits[1].refresh_from_db()
        self.assertEqual((self.fixed.local_start_time.isoformat(), visits[0].local_start_time.isoformat(),
                          visits[1].local_start_time.isoformat()), ('08:00:00', '10:00:00', '15:00:00'))
        self.assertEqual(RouteSegment.objects.filter(status='STALE').count(), 2)
        self.save_route(visits[1], visits[2])
        self.assertEqual(RouteSegment.objects.filter(status='VALID').count(), 1)
        self.assertEqual(VisitRecord.objects.get(pk=record.data['id']).itinerary_id, visits[0].pk)
        self.assertEqual(self.client.get(reverse('replan-history', args=[self.tid])).data['count'], 2)
        self.assertEqual(ChatSession.objects.get(pk=self.sid).messages.count(), 4)
        for messages in self.model_calls:
            self.assertNotIn('synthetic-source-marker', str(messages))
            self.assertNotIn('private-note-marker', str(messages))
            if messages[0]['content'].startswith('Return JSON only:'):
                self.assertNotIn('합성 수목원', str(messages))
                self.assertNotIn('TAGO', str(messages))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('visits-list', args=[self.tid])).status_code, 404)
        self.assertEqual(self.client.get(reverse('trip-route-list', args=[self.tid])).status_code, 404)

    def test_llm_timeout_preserves_conditions_and_retry_finishes_same_workflow(self):
        self.consult()
        before = ChatSession.objects.get(pk=self.sid).conditions
        self.provider.reply.side_effect = AdapterFailure(ErrorCode.UPSTREAM_TIMEOUT, message='synthetic')
        response = self.client.post(reverse('ai-consult-draft', args=[self.sid]), {
            'expected_revision': 1, 'expected_plan_version': 1}, format='json',
            HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value)
        self.assertEqual(response.status_code, 504)
        self.assertFalse(AIProposal.objects.exists())
        self.assertEqual(ChatSession.objects.get(pk=self.sid).conditions, before)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        self.provider.reply.side_effect = self.llm_reply
        proposal = self.draft()
        self.approve(proposal)
        self.assertEqual(Itinerary.objects.filter(trip_id=self.tid).count(), 4)
        self.assertEqual(self.client.post(reverse('ai-consult-message', args=[self.sid]), {'content': '합성'}, format='json').status_code, 403)
