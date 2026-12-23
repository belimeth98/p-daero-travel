import json
from unittest.mock import patch

from django.urls import reverse

from assistant.consult import resolve_destination
from assistant.models import AIProposal, ChatMessage, ChatSession
from assistant.proposal_schema import Constraints
from assistant.proposals import generation_context
from assistant.approval import snapshot
from assistant.overseas_places import city_matches
from destinations.models import Destination
from integrations.policies import ProviderPolicy
from integrations.adapters.overseas.places import GooglePlacesAdapter, PlaceQuery
from trips.models import Itinerary, Trip

from .test_trips import TripApiTestCase


class OverseasConsultTests(TripApiTestCase):
    """Optional verified-map mode remains available; default drafts copy chat names."""
    identifier = 'synthetic-google-tower'
    requested = '합성타워'
    provider_name = '도쿄 합성타워'
    provider_address = '일본 도쿄도 미나토구 합성주소 1'

    def setUp(self):
        super().setUp()
        self.tokyo.name_local = 'Tokyo'
        self.tokyo.save(update_fields=['name_local'])
        self.trip = self.create_trip(city_ids=[self.tokyo.pk], duration_days=3)
        self.tid = self.trip['id']
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid,
            conditions={'pace': 'BALANCED'})
        self.db_place = Destination.objects.create(provider='WIKIDATA', external_id='Q900001',
            city=self.tokyo, name='합성 문화관', category_code='CULTURE')
        ChatMessage.objects.create(session=self.session, role='ASSISTANT', sequence=1,
            content=f'[[{self.requested}]]를 추천해요.')
        self.enterContext(patch.dict('os.environ', {'GOOGLE_MAPS_SERVER_KEY': 'synthetic-key'}))
        self.http = self.enterContext(patch('integrations.adapters.domestic.common.JsonClient.request'))
        self.http.side_effect = self.google_response

    def raw_place(self, **changes):
        return {'id': self.identifier, 'displayName': {'text': self.provider_name},
            'formattedAddress': self.provider_address,
            'addressComponents': [{'types': ['country'], 'shortText': 'JP'},
                                  {'types': ['locality'], 'longText': '미나토구'}],
            'location': {'latitude': 35.1, 'longitude': 139.1},
            'primaryType': 'tourist_attraction', 'types': ['tourist_attraction'], **changes}

    def google_response(self, url, **options):
        row = self.raw_place()
        return {'places': [row]} if url.endswith(':searchText') else row

    def draft(self, **changes):
        self.session.refresh_from_db()
        return self.client.post(reverse('ai-consult-draft', args=[self.session.pk]),
            {'expected_revision': self.session.conditions_revision, 'expected_plan_version': 1,
             'verify_recommended_places': True, **changes}, format='json')

    def model_output(self, ref='M1'):
        return json.dumps({'candidates': [{'changes': [{'action': 'ADD', 'ref': ref,
            'day_index': 1, 'sort_order': 1, 'start': '10:00', 'end': '11:00'}]}]})

    def test_foreign_recommendation_keeps_its_place_id_through_draft_and_approval(self):
        with patch('assistant.proposals.request_reply', return_value=self.model_output()) as model:
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        proposal = response.data['proposal']
        self.assertEqual(proposal['status'], 'VALIDATED')
        manual = proposal['candidates'][0]['changes'][0]['manual_place']
        self.assertEqual((manual['name'], manual['google_place_id'], manual['city_id']),
                         (self.requested, self.identifier, self.tokyo.pk))
        self.assertEqual(response.data['place_checks'][0]['provider'], 'GOOGLE_PLACES')
        self.assertFalse(Itinerary.objects.exists())
        exported = str(model.call_args.args[0])
        for forbidden in (self.identifier, self.provider_name, self.provider_address, self.requested, '35.1', '139.1'):
            self.assertNotIn(forbidden, exported)
        approval = self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal['id']]),
            {'selected_key': '1', 'expected_plan_version': 1}, format='json')
        self.assertEqual(approval.status_code, 200, approval.data)
        item = Itinerary.objects.get(kind='VISIT')
        self.assertEqual((item.title, item.google_place_id, item.city_id), (self.requested, self.identifier, self.tokyo.pk))
        self.assertIsNone(item.destination_id)
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 2)
        persisted = str((AIProposal.objects.get().constraints, AIProposal.objects.get().candidates, list(Itinerary.objects.values())))
        for forbidden in (self.provider_name, self.provider_address, '35.1', '139.1'):
            self.assertNotIn(forbidden, persisted)
        self.assertEqual(Destination.objects.count(), 1)
        self.assertEqual(self.http.call_count, 2)
        self.http.reset_mock()
        again = self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal['id']]),
            {'selected_key': '1', 'expected_plan_version': 1}, format='json')
        self.assertEqual(again.status_code, 200, again.data)
        self.http.assert_not_called()
        context = generation_context(Trip.objects.get(pk=self.tid), Constraints(), [item])[0]
        self.assertNotIn(self.identifier, str((context, snapshot([item]))))

    def test_english_local_names_and_normalized_names_resolve_without_external_search(self):
        self.db_place.name_local = 'Synthetíc Tower'
        self.db_place.save(update_fields=['name_local'])
        found = resolve_destination(Trip.objects.get(pk=self.tid), self.user, 'SYNTHETIC-TOWER')
        self.assertEqual(found.pk, self.db_place.pk)
        self.http.assert_not_called()

    def test_ambiguous_substrings_do_not_choose_the_first_catalog_entry(self):
        self.db_place.name = '합성타워 박물관'
        self.db_place.save(update_fields=['name'])
        Destination.objects.create(provider='WIKIDATA', external_id='Q900002', city=self.tokyo, name='합성타워 공원')
        found = resolve_destination(Trip.objects.get(pk=self.tid), self.user, '합성타워')
        self.assertIsNone(found)
        retained = resolve_destination(Trip.objects.get(pk=self.tid), self.user, '합성타워', retained=self.db_place.pk)
        self.assertEqual(retained.pk, self.db_place.pk)

    def test_catalog_recommendation_is_required_using_its_local_name_without_google(self):
        self.db_place.name_local = 'Synthetic Museum'
        self.db_place.save(update_fields=['name_local'])
        self.session.messages.update(content='[[Synthetic Museum]]를 추천해요.')
        with patch('assistant.proposals.request_reply', return_value=self.model_output('D1')):
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['proposal']['constraints']['required_destination_ids'], [self.db_place.pk])
        self.http.assert_not_called()

    def test_not_found_is_not_replaced_and_explicit_exclusion_allows_alternatives(self):
        self.http.return_value = {'places': []}
        self.http.side_effect = None
        with patch('assistant.proposals.request_reply') as model:
            missing = self.draft()
        self.assertEqual(missing.status_code, 400, missing.data)
        self.assertEqual(missing.data['error']['code'], 'PLACE_RESOLUTION_FAILED')
        self.assertEqual(missing.data['error']['fields']['place_checks'][0]['query'], self.requested)
        model.assert_not_called()
        self.assertFalse(AIProposal.objects.exists())
        self.assertFalse(Itinerary.objects.exists())
        self.http.reset_mock()
        with patch('assistant.proposals.request_reply', return_value=self.model_output('D1')):
            alternative = self.draft(skip_recommended_places=[self.requested])
        self.assertEqual(alternative.status_code, 201, alternative.data)
        self.assertEqual(alternative.data['proposal']['status'], 'VALIDATED')
        self.http.assert_not_called()

    def test_wrong_city_wrong_country_or_ambiguous_ids_stop_generation(self):
        rows = [self.raw_place(formattedAddress='일본 오사카 합성주소',
                   addressComponents=[{'types': ['country'], 'shortText': 'JP'}, {'types': ['locality'], 'longText': '오사카'}]),
                self.raw_place(addressComponents=[{'types': ['country'], 'shortText': 'US'}])]
        for row in rows:
            self.http.side_effect = None
            self.http.return_value = {'places': [row]}
            with self.subTest(row=row['addressComponents']), patch('assistant.proposals.request_reply') as model:
                response = self.draft()
            self.assertEqual(response.status_code, 400, response.data)
            model.assert_not_called()
        self.http.return_value = {'places': [self.raw_place(), self.raw_place(id='another-synthetic-id')]}
        with patch('assistant.proposals.request_reply') as model:
            response = self.draft()
        self.assertEqual(response.data['error']['fields']['place_checks'][0]['status'], 'ambiguous')
        model.assert_not_called()

    def test_service_failure_is_retryable_and_never_saves_raw_error_content(self):
        self.http.side_effect = None
        self.http.return_value = {'error': {'message': 'synthetic restricted provider error'}}
        with patch('assistant.proposals.request_reply') as model:
            response = self.draft()
        self.assertEqual(response.status_code, 503, response.data)
        self.assertTrue(response.data['error']['retryable'])
        self.assertNotIn('synthetic restricted', response.content.decode())
        model.assert_not_called()
        self.assertFalse(AIProposal.objects.exists())

    def test_original_day_and_meal_and_duplicate_recommendation_use_one_lookup(self):
        self.session.conditions = {'pace': 'BALANCED', 'places': [{'query': self.requested, 'day_index': 2, 'meal': 'LUNCH'}]}
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply', return_value=self.model_output()):
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        manual = response.data['proposal']['constraints']['manual_places'][0]
        self.assertEqual((manual['day_index'], manual['meal']), (2, 'LUNCH'))
        self.assertEqual(self.http.call_count, 1)

    def test_a_model_that_ignores_the_recommended_place_is_not_selectable(self):
        with patch('assistant.proposals.request_reply', return_value=self.model_output('D1')):
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        candidate = response.data['proposal']['candidates'][0]
        self.assertFalse(candidate['selectable'])
        self.assertIn('REQUIRED_MANUAL_PLACE_MISSING', candidate['issues'])

    def test_approval_rechecks_identity_and_stale_versions_do_not_call_google(self):
        with patch('assistant.proposals.request_reply', return_value=self.model_output()):
            proposal = self.draft().data['proposal']
        self.http.reset_mock()
        url = reverse('ai-proposal-approval', args=[self.tid, proposal['id']])
        response = self.client.post(url, {'selected_key': '1', 'expected_plan_version': 9}, format='json')
        self.assertEqual(response.status_code, 409)
        self.http.assert_not_called()
        self.http.side_effect = None
        self.http.return_value = self.raw_place(formattedAddress='일본 오사카 합성주소',
            addressComponents=[{'types': ['country'], 'shortText': 'JP'}, {'types': ['locality'], 'longText': '오사카'}])
        response = self.client.post(url, {'selected_key': '1', 'expected_plan_version': 1}, format='json')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(Itinerary.objects.exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)

    def test_unknown_skip_and_disabled_provider_policy_cannot_bypass_checks(self):
        response = self.draft(skip_recommended_places=['없는 추천'])
        self.assertEqual(response.status_code, 400)
        self.http.assert_not_called()
        with patch('assistant.overseas_places.PLACE_POLICY', ProviderPolicy()):
            response = self.draft()
        self.assertEqual(response.status_code, 503, response.data)
        self.assertFalse(AIProposal.objects.exists())
        self.http.assert_not_called()

    def test_english_queries_use_english_google_names(self):
        self.requested = 'Synthetic Tower'
        self.session.messages.update(content='[[Synthetic Tower]]를 추천해요.')
        self.provider_name = 'Tokyo Synthetic Tower'
        with patch('assistant.proposals.request_reply', return_value=self.model_output()):
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        body = self.http.call_args.kwargs['body']
        self.assertEqual(body['languageCode'], 'en')
        self.assertIn('Tokyo Synthetic Tower', body['textQuery'])

    def test_no_local_theme_candidates_can_still_use_verified_overseas_recommendation(self):
        self.session.conditions = {'pace': 'BALANCED', 'notes': ['사진·풍경']}
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply', return_value=self.model_output()):
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['proposal']['status'], 'VALIDATED')

    def test_lookup_budget_blocks_instead_of_silently_dropping_excess_places(self):
        self.session.messages.update(content=f'[[{self.requested}]], [[두번째 합성 장소]]를 추천해요.')
        with patch('assistant.overseas_places.MAX_LOOKUPS', 1), patch('assistant.proposals.request_reply') as model:
            response = self.draft()
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(self.http.call_count, 1)
        self.assertEqual(response.data['error']['fields']['place_checks'][0]['status'], 'limit')
        model.assert_not_called()

    def test_public_proposal_cannot_attach_an_unverified_google_reference(self):
        with patch('assistant.proposals.request_reply') as model:
            response = self.client.post(reverse('ai-proposal-list', args=[self.tid]), {
                'request_type': 'GENERATE', 'expected_plan_version': 1,
                'constraints': {'manual_places': [{'name': '다른 장소 이름', 'city_id': self.tokyo.pk,
                    'google_place_id': self.identifier}]},
            }, format='json')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(AIProposal.objects.exists())
        model.assert_not_called()

    def test_name_alias_does_not_add_an_already_saved_google_place_again(self):
        Itinerary.objects.create(trip_id=self.tid, city=self.tokyo, google_place_id=self.identifier,
            title='이전 상담에서 쓴 이름', day_index=1, end_day_index=1, sort_order=1,
            start_timezone='Asia/Tokyo', end_timezone='Asia/Tokyo')
        with patch('assistant.proposals.request_reply', return_value='{"candidates":[]}'):
            response = self.draft()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['place_checks'][0]['status'], 'exists')
        self.assertEqual(response.data['proposal']['constraints']['manual_places'], [])
        self.assertEqual(Itinerary.objects.count(), 1)

    def test_google_language_validation_stays_within_supported_languages(self):
        result = GooglePlacesAdapter('synthetic-key').fetch(PlaceQuery('JP', text='Tokyo Tower', language_code='invalid'))
        self.assertFalse(result.ok)
        self.http.assert_not_called()

    def test_city_slug_matches_english_city_when_local_name_is_missing(self):
        self.tokyo.name_local = None
        self.tokyo.city_key = 'jp-tokyo'
        self.tokyo.admin_area = '일본 전역처럼 넓은 지역은 도시 별칭이 아니에요'
        from types import SimpleNamespace
        self.assertTrue(city_matches(self.tokyo, SimpleNamespace(country_code='JP', city_name='Tokyo', address='Tokyo Japan')))
        self.assertFalse(city_matches(self.tokyo, SimpleNamespace(country_code='JP', city_name='Osaka', address='Osaka Japan')))

    def test_nearby_place_requires_explicit_location_confirmation_and_keeps_the_same_id(self):
        self.http.side_effect = None
        row = self.raw_place(formattedAddress='일본 요코하마 합성주소',
            addressComponents=[{'types': ['country'], 'shortText': 'JP'}, {'types': ['locality'], 'longText': '요코하마'}])
        self.http.return_value = {'places': [row]}
        with patch('assistant.proposals.request_reply') as model:
            response = self.draft()
        self.assertEqual(response.status_code, 400, response.data)
        issue = response.data['error']['fields']['place_checks'][0]
        self.assertEqual(issue['status'], 'wrong_city')
        self.assertEqual(issue['preview']['address'], row['formattedAddress'])
        self.assertFalse(AIProposal.objects.exists())
        model.assert_not_called()
        confirmation = {key: issue['confirmation'][key] for key in ('query', 'city_id', 'google_place_id')}
        self.http.return_value = row
        with patch('assistant.proposals.request_reply', return_value=self.model_output()):
            response = self.draft(confirmed_places=[confirmation])
        self.assertEqual(response.status_code, 201, response.data)
        proposal = response.data['proposal']
        self.assertEqual(proposal['status'], 'VALIDATED')
        self.assertTrue(proposal['constraints']['manual_places'][0]['location_confirmed'])
        self.assertEqual(proposal['constraints']['manual_places'][0]['google_place_id'], self.identifier)
        approval = self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal['id']]),
            {'selected_key': '1', 'expected_plan_version': 1}, format='json')
        self.assertEqual(approval.status_code, 200, approval.data)
        self.assertEqual(Itinerary.objects.get(kind='VISIT').google_place_id, self.identifier)
        stored = str((list(Itinerary.objects.values()), AIProposal.objects.get().constraints))
        self.assertNotIn(self.provider_name, stored)
        self.assertNotIn(row['formattedAddress'], stored)

    def test_location_confirmation_cannot_cross_country_or_attach_unmentioned_places(self):
        confirmation = {'query': '언급하지 않은 장소', 'city_id': self.tokyo.pk, 'google_place_id': self.identifier}
        response = self.draft(confirmed_places=[confirmation])
        self.assertEqual(response.status_code, 400)
        self.http.assert_not_called()
        confirmation['query'] = self.requested
        self.http.side_effect = None
        self.http.return_value = self.raw_place(addressComponents=[{'types': ['country'], 'shortText': 'US'}])
        with patch('assistant.proposals.request_reply') as model:
            response = self.draft(confirmed_places=[confirmation])
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(AIProposal.objects.exists())
        model.assert_not_called()

    def test_translated_google_name_requires_confirmation_before_binding_its_id(self):
        self.http.side_effect = None
        row = self.raw_place(displayName={'text': 'Google에서 다른 표기로 표시된 장소'})
        self.http.return_value = {'places': [row]}
        with patch('assistant.proposals.request_reply') as model:
            response = self.draft()
        self.assertEqual(response.status_code, 400, response.data)
        issue = response.data['error']['fields']['place_checks'][0]
        self.assertEqual(issue['status'], 'name_confirmation')
        option = issue['options'][0]
        self.assertEqual(option['preview']['name'], row['displayName']['text'])
        model.assert_not_called()
        self.http.return_value = row
        confirmation = {field: option['confirmation'][field] for field in ('query', 'city_id', 'google_place_id')}
        with patch('assistant.proposals.request_reply', return_value=self.model_output()):
            response = self.draft(confirmed_places=[confirmation])
        self.assertEqual(response.status_code, 201, response.data)
        manual = response.data['proposal']['constraints']['manual_places'][0]
        self.assertEqual(manual['name'], self.requested)
        self.assertEqual(manual['google_place_id'], self.identifier)
        self.assertNotIn(row['displayName']['text'], str(AIProposal.objects.get().constraints))

    def test_default_copies_chat_place_without_google_and_excludes_unrelated_database_candidates(self):
        with patch('assistant.proposals.request_reply', return_value=self.model_output()) as model:
            response = self.client.post(reverse('ai-consult-draft', args=[self.session.pk]),
                {'expected_revision': 0, 'expected_plan_version': 1}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['proposal']['status'], 'VALIDATED')
        manual = response.data['proposal']['constraints']['manual_places'][0]
        self.assertEqual(manual['name'], self.requested)
        self.assertNotIn('google_place_id', manual)
        self.assertEqual(response.data['place_checks'][0]['status'], 'copied')
        self.http.assert_not_called()
        model.assert_not_called()
        changes = response.data['proposal']['candidates'][0]['changes']
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]['manual_place']['name'], self.requested)
        proposal = response.data['proposal']
        approval = self.client.post(reverse('ai-proposal-approval', args=[self.tid, proposal['id']]),
            {'selected_key': '1', 'expected_plan_version': 1}, format='json')
        self.assertEqual(approval.status_code, 200, approval.data)
        self.assertEqual(Itinerary.objects.get(kind='VISIT').title, self.requested)
        self.assertIsNone(Itinerary.objects.get(kind='VISIT').google_place_id)
        self.http.assert_not_called()

    def test_chat_recommendations_alone_are_enough_and_are_resumable(self):
        self.session.conditions = {}
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply', return_value=self.model_output()):
            response = self.draft(verify_recommended_places=False)
        self.assertEqual(response.status_code, 201, response.data)
        resumed = self.client.get(reverse('ai-consult-conditions', args=[self.session.pk]))
        self.assertEqual(resumed.data['last_proposal_id'], response.data['proposal']['id'])
        self.http.assert_not_called()

    def test_requested_place_also_mentioned_in_chat_is_copied_with_its_day_and_meal(self):
        self.session.conditions = {'places': [{'query': self.requested, 'day_index': 2, 'meal': 'LUNCH'}]}
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply', return_value=self.model_output()):
            response = self.draft(verify_recommended_places=False)
        self.assertEqual(response.status_code, 201, response.data)
        places = response.data['proposal']['constraints']['manual_places']
        self.assertEqual(len(places), 1)
        self.assertEqual((places[0]['name'], places[0]['day_index'], places[0]['meal']), (self.requested, 2, 'LUNCH'))
        self.http.assert_not_called()

    def test_copy_mode_keeps_chat_names_even_when_local_theme_search_is_empty(self):
        self.session.conditions = {'notes': ['바다·해변']}
        self.session.save(update_fields=['conditions'])
        with patch('assistant.proposals.request_reply', return_value=self.model_output()):
            response = self.draft(verify_recommended_places=False)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['proposal']['status'], 'VALIDATED')
        self.http.assert_not_called()
