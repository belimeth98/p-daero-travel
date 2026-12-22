from datetime import timedelta

from django.utils import timezone

from assistant.models import AIProposal
from trips.models import Trip

from .test_ai_proposals import ProposalApiTestCase


class DraftRemovalTests(ProposalApiTestCase):
    def proposal(self, changes, required):
        trip = Trip.objects.get(pk=self.tid)
        return AIProposal.objects.create(
            trip=trip, request_type='GENERATE', base_plan_version=trip.plan_version, status='VALIDATED',
            expires_at=timezone.now() + timedelta(minutes=30),
            constraints={'required_destination_ids': required},
            candidates=[{'key': '1', 'selectable': True, 'changes': changes, 'issues': [], 'warnings': []}])

    def approve(self, proposal, edits):
        return self.client.post(f'/api/v1/trips/{self.tid}/ai-proposals/{proposal.pk}/approval/', {
            'expected_plan_version': proposal.base_plan_version, 'selected_key': '1', 'edits': edits}, format='json')

    def test_a_removed_addition_is_not_saved_even_when_it_was_required(self):
        add = {'action': 'ADD', 'destination_id': self.place.pk, 'day_index': 1, 'sort_order': 1,
               'start': '10:00', 'end': '11:00'}
        response = self.approve(self.proposal([add], [self.place.pk]), [{'index': 0, 'remove': True}])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(Trip.objects.get(pk=self.tid).itineraries.exists())

    def test_a_saved_item_can_be_removed_from_the_draft(self):
        item = self.itinerary(destination=self.place)
        response = self.approve(self.proposal([], []), [{'itinerary_id': item.pk, 'remove': True}])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(Trip.objects.get(pk=self.tid).itineraries.filter(pk=item.pk).exists())

    def test_an_edit_without_times_is_rejected_unless_it_removes(self):
        response = self.approve(self.proposal([], []), [{'index': 0}])
        self.assertEqual(response.status_code, 400)
