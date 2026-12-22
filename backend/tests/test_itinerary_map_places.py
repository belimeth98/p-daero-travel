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
        )
        self.url = reverse('itinerary-map-place', args=[self.trip['id'], self.item.pk])
        self.enterContext(patch.dict('os.environ', {'GOOGLE_MAPS_SERVER_KEY': 'synthetic-map-key'}))
        self.http = self.enterContext(patch('integrations.adapters.domestic.common.JsonClient.request'))
        self.http.return_value = {'places': [self.place()]}

    def place(self, name='합성해수욕장', address='대한민국 서울 합성로 1', **extra):
        return {'id': 'synthetic-map-id', 'displayName': {'text': name},
                'formattedAddress': address, 'location': {'latitude': 37.5, 'longitude': 127.0},
                'addressComponents': [{'types': ['country'], 'shortText': 'KR'}],
                'attributions': [{'provider': '합성 지도 출처', 'providerUri': 'https://example.com/credit'}], **extra}

    def test_saved_name_and_city_resolve_to_a_google_map_without_writing(self):
        before = Itinerary.objects.values().get(pk=self.item.pk)
        with patch('assistant.proposals.request_reply') as llm:
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['source'], 'GOOGLE_PLACES')
        self.assertEqual(response.data['auto_select'], 0)
        row = response.data['results'][0]
        self.assertEqual(row['latitude'], 37.5)
        self.assertIn('query_place_id=synthetic-map-id', row['map_url'])
        self.assertEqual(row['attributions'][0]['provider'], '합성 지도 출처')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(Itinerary.objects.values().get(pk=self.item.pk), before)
        self.assertEqual(Trip.objects.get(pk=self.trip['id']).plan_version, 1)
        self.assertFalse(Destination.objects.exists())
        llm.assert_not_called()
        args = self.http.call_args.kwargs
        self.assertEqual(args['body']['textQuery'], '서울 합성 해변')
        self.assertEqual(args['body']['regionCode'], 'KR')
        self.assertNotIn('비공개', str(args))

    def test_generic_google_adapter_still_rejects_domestic_registration_country(self):
        result = GooglePlacesAdapter('synthetic-key').fetch(PlaceQuery('KR', text='서울 합성'))
        self.assertFalse(result.ok)
        self.http.assert_not_called()

    def test_catalog_name_hit_uses_existing_coordinates_without_external_call(self):
        place = Destination.objects.create(city=self.seoul, provider='TOURAPI', external_id='synthetic-db',
                                           name='합성해수욕장', latitude=37.51, longitude=127.01)
        result = self.client.get(self.url)
        self.assertEqual(result.data['source'], 'DB')
        self.assertEqual(result.data['results'][0]['id'], place.pk)
        self.assertEqual(result.data['auto_select'], 0)
        self.http.assert_not_called()

    def test_multiple_or_different_name_or_uncertain_city_require_selection(self):
        for places in ([self.place(), self.place(id='synthetic-other-id')],
                       [self.place(name='합성 해변 카페')], [self.place(address='대한민국 부산 합성로 1')]):
            with self.subTest(places=len(places)):
                self.http.return_value = {'places': places}
                result = self.client.get(self.url)
                self.assertEqual(result.status_code, 200)
                self.assertIsNone(result.data['auto_select'])
                self.assertTrue(result.data['results'])

    def test_results_outside_country_or_without_coordinates_are_not_map_candidates(self):
        self.http.return_value = {'places': [self.place(location=None)]}
        # A malformed coordinate is an upstream response error, not a valid marker.
        self.assertEqual(self.client.get(self.url).status_code, 502)
        missing = self.place(); del missing['location']
        self.http.return_value = {'places': [missing]}
        self.assertEqual(self.client.get(self.url).data['results'], [])
        self.http.return_value = {'places': [self.place(addressComponents=[{'types': ['country'], 'shortText': 'JP'}])]}
        self.assertEqual(self.client.get(self.url).data['results'], [])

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
        with patch.dict('os.environ', {'GOOGLE_MAPS_SERVER_KEY': ''}):
            result = self.client.get(self.url)
        self.assertEqual(result.status_code, 503)
        self.assertEqual(result.data['error']['setting'], 'GOOGLE_MAPS_SERVER_KEY')
        with patch('trips.map_places.MAP_PLACE_POLICY', DENY_ALL):
            self.assertEqual(self.client.get(self.url).status_code, 503)
        self.http.assert_not_called()

    def test_plan_change_during_lookup_rejects_stale_result(self):
        def change(*args, **kwargs):
            Trip.objects.filter(pk=self.trip['id']).update(plan_version=F('plan_version') + 1)
            return {'places': [self.place()]}
        self.http.side_effect = change
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertNotIn('results', response.data)
