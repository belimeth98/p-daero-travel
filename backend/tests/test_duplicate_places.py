from unittest.mock import patch

from assistant.candidate_selection import ranked_candidates
from assistant.consult import Conditions, add_recommendations
from assistant.place_matching import find_catalog_place
from assistant.proposal_schema import Constraints
from assistant.proposals import available_places
from destinations.models import Destination
from trips.models import Trip

from .test_ai_proposals import ProposalApiTestCase


class DuplicateCatalogPlaceTests(ProposalApiTestCase):
    """Two catalog sources can list one sight; a draft must not offer it twice."""

    def setUp(self):
        super().setUp()
        self.model_trip = Trip.objects.get(pk=self.tid)
        self.place.is_active = False
        self.place.save(update_fields=['is_active'])
        self.prefix = self.seoul.name_ko.split()[-1]

    def place_named(self, name, address='합성로 100'):
        return Destination.objects.create(provider='TOURAPI', external_id=f'synthetic-twin-{name}-{address}',
            city=self.seoul, name=name, address=address, category_code='ATTRACTION')

    def ranked_ids(self, constraints=None, items=()):
        rows = available_places(self.model_trip)
        return {place.pk for place in ranked_candidates(self.model_trip, constraints or Constraints(), items, rows)}

    def test_only_one_row_of_a_sight_is_a_candidate(self):
        twins = {self.place_named('합성해변').pk, self.place_named(f'{self.prefix} 합성해변', '합성로  100').pk}
        self.assertEqual(len(self.ranked_ids() & twins), 1)

    def test_twin_of_a_saved_or_required_place_is_not_offered(self):
        first = self.place_named('합성해변')
        self.place_named(f'{self.prefix} 합성해변')
        self.assertEqual(self.ranked_ids(items=[self.itinerary(destination=first)]), set())
        self.assertEqual(self.ranked_ids(Constraints(required_destination_ids=[first.pk])), set())

    def test_other_names_or_addresses_stay_separate(self):
        places = {self.place_named('합성해변').pk, self.place_named('합성해변 박물관').pk,
                  self.place_named('합성해변', '다른로 1').pk,
                  self.place_named('주소없는곳', '').pk, self.place_named(f'{self.prefix} 주소없는곳', '').pk}
        self.assertEqual(self.ranked_ids(), places)

    def test_a_chat_name_resolves_to_one_of_the_twins(self):
        twins = {self.place_named('합성해변').pk, self.place_named(f'{self.prefix} 합성해변').pk}
        match = find_catalog_place(available_places(self.model_trip), '합성해변')
        self.assertIn(match.pk, twins)

    def test_a_chat_recommendation_of_a_twin_is_already_requested(self):
        first = self.place_named('합성해변')
        self.place_named('합성 옛 이름', '합성로 100')
        twin = self.place_named(f'{self.prefix} 합성해변')
        constraints = Constraints(required_destination_ids=[first.pk])
        with patch('assistant.consult.recommended_names', return_value=[twin.name]), \
                patch('assistant.consult.stored_conditions', return_value=Conditions()), \
                patch('assistant.consult.find_catalog_place', return_value=twin):
            checks = add_recommendations(self.model_trip, None, constraints)
        self.assertEqual([check['status'] for check in checks], ['exists'])
        self.assertEqual(constraints.required_destination_ids, [first.pk])
