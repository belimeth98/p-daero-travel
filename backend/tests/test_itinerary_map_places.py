from unittest.mock import patch

from django.db.models import F
from django.urls import reverse
from rest_framework.test import APIClient

from destinations.models import Destination
from integrations.adapters.overseas.places import GooglePlacesAdapter, PlaceQuery
from integrations.policies import DENY_ALL
from trips.models import Itinerary, Trip

from .test_trips import TripApiTestCase


class ItineraryMapPlaceTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip()
        self.item = Itinerary.objects.create(
            trip_id=self.trip['id'], city=self.seoul, title='합성 해변', kind='VISIT',
            day_index=1, end_day_index=1, sort_order=1,
            start_timezone='Asia/Seoul', end_timezone='Asia/Seoul', private_note='비공개 일정 메모',
            kakao_place_id='1001',
        )
        self.url = reverse('itinerary-map-place', args=[self.trip['id'], self.item.pk])
        self.enterContext(patch.dict('os.environ', {'KAKAO_REST_API_KEY': 'synthetic-map-key'}))
        self.http = self.enterContext(patch('integrations.adapters.domestic.common.JsonClient.request'))
        self.http.return_value = {'documents': [self.place()]}

    def place(self, name='합성해수욕장', address='서울 합성로 1', **extra):
        return {'id': '1001', 'place_name': name, 'address_name': address, 'x': '127.0', 'y': '37.5', **extra}

    def test_saved_place_id_resolves_to_a_kakao_map_without_writing(self):
        before = Itinerary.objects.values().get(pk=self.item.pk)
        with patch('assistant.proposals.request_reply') as llm:
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['source'], 'KAKAO_LOCAL')
        self.assertEqual(response.data['auto_select'], 0)
        row = response.data['results'][0]
        self.assertEqual(row['latitude'], 37.5)
        self.assertEqual(row['map_url'], 'https://place.map.kakao.com/1001')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(Itinerary.objects.values().get(pk=self.item.pk), before)
        self.assertEqual(Trip.objects.get(pk=self.trip['id']).plan_version, 1)
        self.assertFalse(Destination.objects.exists())
        llm.assert_not_called()
        args = self.http.call_args.kwargs
        self.assertEqual(args['params']['query'], '서울 합성 해변')
        self.assertNotIn('비공개', str(args))

    def test_generic_google_adapter_still_rejects_domestic_registration_country(self):
        result = GooglePlacesAdapter('synthetic-key').fetch(PlaceQuery('KR', text='서울 합성'))
        self.assertFalse(result.ok)
        self.http.assert_not_called()

    def test_catalog_name_hit_uses_existing_coordinates_without_external_call(self):
        self.item.kakao_place_id = None; self.item.save()
        place = Destination.objects.create(city=self.seoul, provider='TOURAPI', external_id='synthetic-db',
                                           name='합성해수욕장', latitude=37.51, longitude=127.01)
        result = self.client.get(self.url)
        self.assertEqual(result.data['source'], 'DB')
        self.assertEqual(result.data['results'][0]['id'], place.pk)
        self.assertEqual(result.data['auto_select'], 0)
        self.http.assert_not_called()

    def test_results_outside_country_or_without_coordinates_are_not_map_candidates(self):
        # A malformed coordinate is an upstream response error, not a valid marker.
        self.http.return_value = {'documents': [self.place(x='not-a-number')]}
        self.assertEqual(self.client.get(self.url).status_code, 502)

    def test_anonymous_other_owner_and_other_trip_itinerary_do_not_call_provider(self):
        self.assertEqual(APIClient().get(self.url).status_code, 401)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.client.force_login(self.user)
        another = self.create_trip()
        other_url = reverse('itinerary-map-place', args=[another['id'], self.item.pk])
        self.assertEqual(self.client.get(other_url).status_code, 404)
        self.http.assert_not_called()

    def test_cancelled_non_place_and_inactive_city_never_call_provider(self):
        self.item.status = 'CANCELLED'; self.item.save()
        self.assertEqual(self.client.get(self.url).data['results'], [])
        self.item.status = 'PLANNED'; self.item.kind = 'MOVE'; self.item.save()
        self.assertEqual(self.client.get(self.url).data['results'], [])
        self.item.kind = 'VISIT'; self.item.save()
        self.seoul.is_enabled = False; self.seoul.save()
        self.assertEqual(self.client.get(self.url).data['results'], [])
        self.http.assert_not_called()

    def test_missing_key_and_policy_denial_return_safe_errors(self):
        with patch.dict('os.environ', {'KAKAO_REST_API_KEY': ''}):
            result = self.client.get(self.url)
        self.assertEqual(result.status_code, 503)
        self.assertEqual(result.data['error']['setting'], 'KAKAO_REST_API_KEY')
        with patch('trips.map_places.KAKAO_LOCAL_POLICY', DENY_ALL):
            self.assertEqual(self.client.get(self.url).status_code, 503)
        self.http.assert_not_called()

    def test_plan_change_during_lookup_rejects_stale_result(self):
        def change(*args, **kwargs):
            Trip.objects.filter(pk=self.trip['id']).update(plan_version=F('plan_version') + 1)
            return {'documents': [self.place()]}
        self.http.side_effect = change
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertNotIn('results', response.data)

    def test_saved_kakao_place_id_selects_only_that_place(self):
        self.item.kakao_place_id = '1002'; self.item.save()
        Destination.objects.create(city=self.seoul, provider='TOURAPI', external_id='synthetic-db',
                                   name='합성해변', latitude=37.51, longitude=127.01)
        self.http.return_value = {'documents': [self.place(), self.place(id='1002', name='합성 다른 이름')]}
        data = self.client.get(self.url).data
        self.assertEqual((data['source'], data['auto_select']), ('KAKAO_LOCAL', 0))
        self.assertEqual([row['map_url'] for row in data['results']], ['https://place.map.kakao.com/1002'])
        self.assertEqual(self.http.call_args.kwargs['params']['size'], 15)

    def test_itinerary_without_place_id_or_catalog_match_offers_unconfirmed_name_results(self):
        self.item.kakao_place_id = None; self.item.save()
        self.http.return_value = {'documents': [self.place(), self.place(id='1002', name='합성 다른 이름')]}
        data = self.client.get(self.url).data
        self.assertEqual((data['source'], data['auto_select']), ('KAKAO_LOCAL', None))
        self.assertEqual([row['map_url'] for row in data['results']],
                         ['https://place.map.kakao.com/1001', 'https://place.map.kakao.com/1002'])
        self.assertIsNone(Itinerary.objects.get(pk=self.item.pk).kakao_place_id)

    def test_missing_saved_kakao_place_id_never_shows_another_place(self):
        self.item.kakao_place_id = '9999'; self.item.save()
        data = self.client.get(self.url).data
        self.assertEqual(data['results'], [])
        self.assertIsNone(data['auto_select'])
