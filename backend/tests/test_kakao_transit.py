from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from integrations.adapters.domestic.kakao_transit import KakaoTransitAdapter
from integrations.adapters.domestic.road import ROAD_POLICIES
from integrations.policies import DataUse
from transport.domestic import DomesticTransport
from transport.search import search_routes

from .test_domestic_road import route_query
from .test_trip_routes import TripRouteApiTestCase


def route(*, fare=1450, types=('WALKING', 'BUS', 'SUBWAY'), **updates):
    return {'properties': {'type': 'BUS_AND_SUBWAY', 'totalDistance': 5321,
                           'totalTime': 1500, 'transfers': 1, 'fare': {'value': fare}, **updates},
            'steps': [{'properties': {'type': kind}, 'path': {'points': [[127, 37]]}} for kind in types]}


class KakaoTransitTests(SimpleTestCase):
    def setUp(self):
        self.http = Mock()
        self.http.request.return_value = {'status': 'OK', 'routes': [route()]}
        self.adapter = KakaoTransitAdapter('synthetic-key', client=self.http)

    def test_summary_units_source_and_per_person_fare(self):
        result = self.adapter.fetch(route_query(allowed_modes=['TRANSIT']))
        self.assertTrue(result.ok)
        option = result.data[0]
        self.assertEqual((option.provider, option.mode), ('KAKAO_TRANSIT', 'TRANSIT'))
        self.assertEqual((option.distance_m, option.duration_sec, option.transfer_count), (5321, 1500, 1))
        self.assertEqual(option.costs[0].amount, 1450)
        self.assertEqual(option.costs[0].cost_basis, 'PER_PERSON')
        self.assertIsNone(option.geometry)
        self.assertIsNone(option.legs)
        params = self.http.request.call_args.kwargs['params']
        self.assertEqual((params['start_x'], params['start_y']), (127.4, 36.3))
        self.assertEqual(self.http.request.call_args.kwargs['headers'], {'Authorization': 'KakaoAK synthetic-key'})

    def test_zero_fare_missing_fare_and_walking_are_distinct(self):
        for fare, status in ((0, 'VERIFIED'), (None, 'PARTIAL')):
            self.http.request.return_value = {'status': 'OK', 'routes': [route(fare=fare)]}
            result = self.adapter.fetch(route_query())
            self.assertEqual(result.data[0].verification_status, status)
            self.assertEqual(result.data[0].costs[0].amount, fare)
        self.http.request.return_value = {'status': 'OK', 'routes': [route(fare=0, types=('WALKING',))]}
        option = self.adapter.fetch(route_query()).data[0]
        self.assertEqual((option.mode, option.verification_status, option.costs), ('WALK', 'WALK_ONLY', []))

    def test_empty_invalid_and_provider_limit_responses(self):
        for status in ('NO_RESULTS', 'STARTNODES_NULL', 'ENDNODES_NULL'):
            self.http.request.return_value = {'status': status}
            self.assertEqual(self.adapter.fetch(route_query()).data, [])
        for payload, code in (({'status': 'INVALID_REQUEST'}, 'INVALID_REQUEST'),
                              ({'code': -10}, 'RATE_LIMITED'),
                              ({'status': 'OK', 'routes': {}}, 'INVALID_RESPONSE'),
                              ({'status': 'OK', 'routes': [route(totalTime=-1)]}, 'INVALID_RESPONSE')):
            self.http.request.return_value = payload
            self.assertEqual(self.adapter.fetch(route_query()).error.code, code)

    def test_mode_country_and_missing_key_validation_precedes_http(self):
        self.assertFalse(self.adapter.fetch(route_query(allowed_modes=['WALK'])).ok)
        query = route_query(); query.origin.country_code = 'JP'
        self.assertFalse(self.adapter.fetch(query).ok)
        self.assertEqual(KakaoTransitAdapter('', client=self.http).fetch(route_query()).error.code, 'AUTH_ERROR')
        self.http.request.assert_not_called()

    def test_default_service_uses_kakao_and_projects_only_display_fields(self):
        service = DomesticTransport(env={'KAKAO_REST_API_KEY': 'synthetic'}, client=self.http)
        result = search_routes(route_query(allowed_modes=['TRANSIT']), transport=service).response()
        self.assertEqual(service.transit_provider, 'KAKAO_TRANSIT')
        self.assertEqual(result['provider_errors'], [])
        self.assertEqual(result['options'][0]['provider'], 'KAKAO_TRANSIT')
        self.assertEqual(result['options'][0]['duration_sec'], 1500)
        self.assertNotIn('geometry', result['options'][0])
        self.assertIsNone(result['recommended'])
        for use in (DataUse.PERSIST, DataUse.CACHE, DataUse.CALCULATE, DataUse.AI_EXPORT):
            self.assertFalse(ROAD_POLICIES['KAKAO_TRANSIT'].allows('duration_sec', use, ttl_seconds=60))

    def test_odsay_can_still_be_explicitly_selected(self):
        self.http.request.return_value = {'error': {'code': '500', 'message': '[ApiKeyAuthFailed] synthetic'}}
        service = DomesticTransport(env={'KAKAO_REST_API_KEY': 'synthetic', 'ODSAY_API_KEY': 'synthetic',
                                         'DOMESTIC_TRANSIT_PROVIDER': 'ODSAY'}, client=self.http)
        result = search_routes(route_query(allowed_modes=['TRANSIT']), transport=service).response()
        self.assertEqual(result['provider_errors'][0]['provider'], 'ODSAY')
        self.assertEqual(result['provider_errors'][0]['code'], 'AUTH_ERROR')


class MissingItineraryLocationTests(TripRouteApiTestCase):
    def test_named_manual_places_are_not_routed_using_the_city_center(self):
        self.seoul.latitude = 37.5; self.seoul.longitude = 127
        self.seoul.save()
        nothing = type('Result', (), {'ok': True, 'data': []})()
        with patch('integrations.adapters.domestic.kakao_local.KakaoLocalAdapter.fetch', return_value=nothing):
            response = self.client.post(self.search_url, {
                'from_itinerary_id': self.start.pk, 'to_itinerary_id': self.end.pk, 'expected_plan_version': 1,
            }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('주소', str(response.data['error']['fields']))
