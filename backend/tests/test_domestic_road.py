from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

from django.test import SimpleTestCase

from common.dto import ApiResultDTO, CoordinateDTO, LocationDTO, RouteQueryDTO, TransportOptionDTO
from integrations.adapters.domestic.common import JsonClient
from integrations.adapters.domestic.road import ROAD_POLICIES, KakaoMobilityAdapter, OdsayTransitAdapter, TmapWalkingAdapter
from integrations.policies import DataUse


def route_query(**overrides):
    return RouteQueryDTO(
        origin=LocationDTO(name="출발", location_type="COORDINATE", country_code="KR",
                           coordinate=CoordinateDTO(latitude=36.3, longitude=127.4)),
        destination=LocationDTO(name="도착", location_type="COORDINATE", country_code="KR",
                                coordinate=CoordinateDTO(latitude=36.4, longitude=127.5)),
        **overrides,
    )


class DomesticRoadTests(SimpleTestCase):
    def setUp(self):
        self.client_stub = Mock()

    def test_car_reads_toll_and_does_not_use_taxi_fare(self):
        self.client_stub.request.return_value = {"routes": [
            {"result_code": 0, "summary": {"distance": 5000, "duration": 900, "fare": {"toll": 0, "taxi": 8000}}},
            {"result_code": 0, "summary": {"distance": 5200, "duration": 950, "fare": {"taxi": 9000}}},
        ]}
        result = KakaoMobilityAdapter("synthetic", client=self.client_stub).fetch(route_query())
        self.assertTrue(result.ok, result.error)
        first, second = result.data
        self.assertEqual(first.costs[0].amount, 0)
        self.assertEqual(first.costs[0].cost_type, "TOLL")
        self.assertIsNone(second.costs[0].amount)
        self.assertEqual(second.verification_status, "PARTIAL")
        self.assertEqual(first.distance_m, 5000)
        self.assertIsNone(first.geometry)
        self.assertEqual(ApiResultDTO[list[TransportOptionDTO]].model_validate_json(result.model_dump_json()).data,
                         result.data)
        self.assertEqual(self.client_stub.request.call_args.kwargs["params"]["origin"], "127.4,36.3")

    def test_walking_search_reads_geojson_summary_only(self):
        self.client_stub.request.return_value = {"features": [
            {"properties": {"totalDistance": 1200, "totalTime": 840}, "geometry": {"coordinates": [[127.4, 36.3]]}},
        ]}
        adapter = TmapWalkingAdapter("synthetic", client=self.client_stub)
        result = adapter.fetch(route_query(allowed_modes=["WALK"]))
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.data[0].duration_sec, 840)
        self.assertEqual(result.data[0].mode, "WALK")
        self.assertIsNone(result.data[0].geometry)
        self.assertEqual(self.client_stub.request.call_args.kwargs["body"]["reqCoordType"], "WGS84GEO")

    def test_transit_converts_minutes_and_distinguishes_walk_only(self):
        self.client_stub.request.return_value = {"result": {"path": [
            {"info": {"totalDistance": 5300, "totalTime": 25, "payment": 1500},
             "subPath": [{"trafficType": 3}, {"trafficType": 1}, {"trafficType": 2}]},
            {"info": {"totalDistance": 1500, "totalTime": 19}, "subPath": [{"trafficType": 3}]},
        ]}}
        result = OdsayTransitAdapter("encoded%2Bkey", client=self.client_stub).fetch(route_query())
        self.assertTrue(result.ok, result.error)
        transit, walking = result.data
        self.assertEqual((transit.duration_sec, transit.transfer_count), (1500, 1))
        self.assertEqual(transit.costs[0].cost_basis, "PER_PERSON")
        self.assertEqual((walking.mode, walking.verification_status), ("WALK", "WALK_ONLY"))
        self.assertEqual(walking.costs, [])
        self.assertEqual(self.client_stub.request.call_args.kwargs["params"]["apiKey"], "encoded+key")

    def test_documented_empty_is_distinct_from_invalid_payload_or_missing_key(self):
        for payload, expected in (({"error": {"code": "-98"}}, "empty"), ({"result": {}}, "INVALID_RESPONSE"),
                                  ({"error": [{"code": "-9"}]}, "INVALID_REQUEST")):
            with self.subTest(expected=expected):
                self.client_stub.request.return_value = payload
                result = OdsayTransitAdapter("synthetic", client=self.client_stub).fetch(route_query())
                if expected == "empty":
                    self.assertTrue(result.ok)
                    self.assertEqual(result.data, [])
                    self.assertEqual(result.warnings, ["WALK_SEARCH_SUGGESTED"])
                else:
                    self.assertEqual(result.error.code, expected)
        self.client_stub.reset_mock()
        self.assertEqual(KakaoMobilityAdapter("", client=self.client_stub).fetch(route_query()).error.code,
                         "AUTH_ERROR")
        self.assertEqual(KakaoMobilityAdapter("synthetic", client=self.client_stub).fetch(
            route_query(allowed_modes=["BUS"])).error.code, "UNSUPPORTED_MODE")
        self.client_stub.request.assert_not_called()

    def test_read_policies_allow_limited_read_only_use(self):
        for policy in ROAD_POLICIES.values():
            for use in (DataUse.PERSIST, DataUse.CACHE, DataUse.AI_EXPORT):
                self.assertFalse(policy.allows("distance_m", use, ttl_seconds=60))
            self.assertFalse(policy.allows("geometry", DataUse.DISPLAY))
        self.assertFalse(ROAD_POLICIES["ODSAY"].allows("duration_sec", DataUse.CALCULATE))


class DomesticHttpTests(SimpleTestCase):
    def test_http_errors_and_timeouts_never_expose_urls_or_body(self):
        opener = Mock()
        client = JsonClient(opener=opener)
        adapter = KakaoMobilityAdapter("never-include-key", client=client)
        scenarios = [
            (HTTPError("https://example.com/?key=secret", 429, "secret", {}, BytesIO(b"secret")), "RATE_LIMITED", True),
            (HTTPError("https://example.com/?key=secret", 403, "secret", {}, BytesIO(b"secret")), "AUTH_ERROR", False),
            (URLError(TimeoutError("secret")), "UPSTREAM_TIMEOUT", True),
            (OSError("secret"), "UPSTREAM_ERROR", True),
        ]
        for exc, code, retryable in scenarios:
            with self.subTest(code=code):
                opener.open.side_effect = exc
                result = adapter.fetch(route_query())
                self.assertEqual((result.error.code, result.error.retryable), (code, retryable))
                self.assertNotIn("secret", result.model_dump_json())
                self.assertNotIn("never-include-key", result.model_dump_json())

    def test_non_json_unexpected_json_and_redirect_fail_without_raw_data(self):
        opener = Mock()
        adapter = TmapWalkingAdapter("synthetic", client=JsonClient(opener=opener))
        for raw in (b"<html>secret</html>", b"[]"):
            opener.open.return_value = BytesIO(raw)
            self.assertEqual(adapter.fetch(route_query()).error.code, "INVALID_RESPONSE")
        opener.open.side_effect = HTTPError("https://example.com", 302, "", {}, BytesIO(b""))
        self.assertEqual(adapter.fetch(route_query()).error.http_status, 302)
