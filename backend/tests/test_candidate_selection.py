from datetime import timedelta

from django.utils import timezone

from accounts.models import TravelProfile
from assistant.candidate_selection import ranked_candidates
from assistant.models import AIProposal
from assistant.proposal_schema import Constraints
from assistant.proposals import available_places, generation_context
from destinations.models import Destination, Favorite
from records.models import VisitRecord
from trips.models import Trip

from .test_ai_proposals import ProposalApiTestCase


class CandidateSelectionTests(ProposalApiTestCase):
    def setUp(self):
        super().setUp()
        self.model_trip = Trip.objects.get(pk=self.tid)
        self.place.is_active = False
        self.place.save(update_fields=['is_active'])

    def place_named(self, name, category='ATTRACTION'):
        return Destination.objects.create(provider='TOURAPI', external_id=f'synthetic-rank-{name}',
            city=self.seoul, name=name, category_code=category)

    def rank(self, constraints=None, items=()):
        return ranked_candidates(self.model_trip, constraints or Constraints(), items, available_places(self.model_trip))

    def test_equal_scores_do_not_take_the_first_id_block_and_retries_are_stable(self):
        places = [self.place_named(f'{prefix} 합성 {index:02}') for prefix in ('가', '하') for index in range(25)]
        first = generation_context(self.model_trip, Constraints(), [])[1]
        again = generation_context(self.model_trip, Constraints(), [])[1]
        self.assertEqual(first, again)
        selected = set(first.values())
        self.assertEqual(len(selected), 18)
        self.assertNotEqual(selected, {place.pk for place in places[:18]})
        self.assertTrue(selected & {place.pk for place in places[:25]})
        self.assertTrue(selected & {place.pk for place in places[25:]})

    def test_preferences_and_own_favorites_rank_ahead_of_source_order(self):
        ordinary = self.place_named('가 일반 문화', 'CULTURE')
        favorite = self.place_named('하 찜 문화', 'CULTURE')
        food = self.place_named('힣 음식점', 'FOOD')
        Favorite.objects.create(user=self.user, destination=favorite)
        TravelProfile.objects.create(user=self.user, preferred_categories=['FOOD'])
        ranked = [place.pk for place in self.rank()]
        self.assertEqual(ranked[0], favorite.pk)
        self.assertLess(ranked.index(food.pk), ranked.index(ordinary.pk))
        Favorite.objects.create(user=self.other, destination=ordinary)
        TravelProfile.objects.create(user=self.other, preferred_categories=['CULTURE'])
        self.assertEqual([place.pk for place in self.rank()], ranked)

    def test_recent_proposals_lower_repeated_places_without_losing_explicit_requests(self):
        for index in range(12):
            self.place_named(f'합성 후보 {index}')
        repeated = self.rank()[0]
        AIProposal.objects.create(trip=self.model_trip, request_type='GENERATE', base_plan_version=1,
            status='VALIDATED', expires_at=timezone.now() + timedelta(minutes=30),
            candidates=[{'changes': [{'action': 'ADD', 'destination_id': repeated.pk}]}])
        self.assertEqual(self.rank()[-1].pk, repeated.pk)
        context, refs, _ = generation_context(self.model_trip, Constraints(required_destination_ids=[repeated.pk]), [])
        self.assertEqual(refs['D1'], repeated.pk)
        self.assertTrue(context['places'][0]['required'])

    def test_saved_and_visited_places_are_not_optional_additions_but_can_be_required(self):
        saved = self.place_named('합성 저장 장소')
        visited = self.place_named('합성 방문 장소')
        new = self.place_named('합성 새 장소')
        item = self.itinerary(destination=saved)
        VisitRecord.objects.create(trip=self.model_trip, city=self.seoul, destination=visited,
            place_label='합성 방문', timezone='Asia/Seoul')
        self.assertEqual([place.pk for place in self.rank(items=[item])], [new.pk])
        _, refs, _ = generation_context(self.model_trip,
            Constraints(required_destination_ids=[saved.pk, visited.pk]), [item])
        self.assertTrue({saved.pk, visited.pk}.issubset(refs.values()))

    def test_only_the_owners_visit_categories_affect_new_candidates(self):
        history = self.place_named('합성 방문 문화', 'CULTURE')
        culture = self.place_named('합성 새 문화', 'CULTURE')
        nature = self.place_named('합성 자연', 'ATTRACTION')
        VisitRecord.objects.create(trip=self.model_trip, city=self.seoul, destination=history,
            place_label='합성 문화 방문', timezone='Asia/Seoul')
        ranked = [place.pk for place in self.rank()]
        self.assertEqual(ranked[0], culture.pk)
        self.assertNotIn(history.pk, ranked)
        self.client.force_login(self.other)
        other_trip = self.create_trip()
        VisitRecord.objects.create(trip_id=other_trip['id'], city=self.seoul, destination=nature,
            place_label='다른 사용자 방문', timezone='Asia/Seoul')
        self.assertEqual([place.pk for place in self.rank()], ranked)

    def test_wanted_places_lead_the_candidates_and_carry_their_priority(self):
        for index in range(20):
            self.place_named(f'합성 음식 {index}', 'FOOD')
            self.place_named(f'합성 자연 {index}')
        favorite = self.place_named('하 합성 찜', 'CULTURE')
        Favorite.objects.create(user=self.user, destination=favorite)
        TravelProfile.objects.create(user=self.user, preferred_categories=['FOOD'])
        context, refs, _ = generation_context(self.model_trip, Constraints(), [])
        self.assertEqual(refs['D1'], favorite.pk)
        self.assertEqual(context['places'][0]['priority'], 2)
        categories = [Destination.objects.get(pk=pk).category_code for pk in refs.values()]
        self.assertEqual(categories[1:12], ['FOOD'] * 11)
        self.assertEqual(categories[12:], ['ATTRACTION'] * 6)
        self.assertNotIn('priority', context['places'][-1])

    def test_a_recently_shown_favorite_still_outranks_other_places(self):
        favorite = self.place_named('하 합성 찜')
        self.place_named('가 합성 일반')
        Favorite.objects.create(user=self.user, destination=favorite)
        AIProposal.objects.create(trip=self.model_trip, request_type='GENERATE', base_plan_version=1,
            status='VALIDATED', expires_at=timezone.now() + timedelta(minutes=30),
            candidates=[{'changes': [{'action': 'ADD', 'destination_id': favorite.pk}]}])
        self.assertEqual(self.rank()[0].pk, favorite.pk)
