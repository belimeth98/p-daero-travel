from datetime import UTC, datetime
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from common.dto import CoordinateDTO, LocationDTO, RouteQueryDTO
from integrations.adapters.domestic.common import AdapterFailure
from integrations.adapters.domestic.tago import EXPRESS_BUS, TRAIN, TagoAdapter
from integrations.policies import DataUse
from transport.domestic import DomesticTransport
from transport.search import eligible_providers
from transport.stops import STOP_LOOKUP_POLICY, nearby_stops, normalized_name, region_name

from .test_domestic_tago import envelope
from .test_trips import TripApiTestCase


class StopMatchingTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.point = CoordinateDTO(latitude=37.3, longitude=127.0)
        self.client = Mock()
        self.place = {"id": "kakao-private-id", "place_name": "수원역 경부선", "address_name": "경기 수원시 테스트동 1",
                      "x": "127.0", "y": "37.27"}
        self.references = [{"nodeid": "NAT_TEST1", "nodename": "수원"}]
        self.client.request.side_effect = self.payload
        self.service = DomesticTransport(env={"KAKAO_REST_API_KEY": "synthetic", "DATA_GO_KR_KEY": "synthetic"}, client=self.client)

    def payload(self, url, **kwargs):
        if "kakao.com" in url:
            return {"documents": [self.place], "meta": {"is_end": True}}
        if url.endswith("GetCtyCodeList"):
            return envelope([{"citycode": 31, "cityname": "경기도"}])
        return envelope(self.references)

    def test_address_point_is_sorted_and_joined_to_official_reference_only(self):
        stops, warnings = nearby_stops("RAIL", self.point, transport=self.service)
        self.assertEqual(warnings, [])
        self.assertEqual(stops[0]["external_id"], "NAT_TEST1")
        self.assertEqual(stops[0]["service_provider"], "TAGO_TRAIN")
        self.assertEqual(stops[0]["name"], "수원")
        self.assertLess(stops[0]["distance_m"], 4000)
        self.assertNotIn("kakao-private-id", str(stops))
        self.assertNotIn("coordinate", stops[0])
        self.assertEqual(self.client.request.call_args_list[0].kwargs["params"]["sort"], "distance")

    def test_unmatched_subway_and_ambiguous_official_names_are_never_guessed(self):
        self.place["place_name"] = "가상지하철역 4호선"
        self.assertEqual(nearby_stops("RAIL", self.point, transport=self.service)[0], [])
        cache.clear()
        self.place["place_name"] = "수원역 경부선"
        self.references.append({"nodeid": "DIFFERENT", "nodename": "수원"})
        self.assertEqual(nearby_stops("RAIL", self.point, transport=self.service)[0], [])

    def test_only_public_metadata_is_cached_kakao_lookup_runs_again(self):
        nearby_stops("RAIL", self.point, transport=self.service)
        self.client.reset_mock()
        nearby_stops("RAIL", self.point, transport=self.service)
        self.client.request.assert_called_once()
        self.assertIn("kakao.com", self.client.request.call_args.args[0])
        for use in (DataUse.PERSIST, DataUse.AI_EXPORT):
            self.assertFalse(STOP_LOOKUP_POLICY.allows("stops", use))

    def test_provider_failure_is_propagated_and_missing_key_does_not_fabricate_codes(self):
        self.client.request.side_effect = AdapterFailure("AUTH_ERROR")
        with self.assertRaises(AdapterFailure):
            nearby_stops("RAIL", self.point, transport=self.service)

    def test_bus_and_airport_normalization_preserves_terminal_identity(self):
        self.assertEqual(normalized_name("대전복합터미널", "BUS"), "대전복합")
        self.assertEqual(normalized_name("안산종합버스터미널", "BUS"), "안산")
        self.assertEqual(normalized_name("김포국제공항", "FLIGHT"), "김포")
        self.assertEqual(region_name("전라북도"), region_name("전북특별자치도"))

    def test_bus_keeps_distinct_official_codes_for_an_exact_duplicate_label(self):
        self.place.update(place_name="가온복합터미널", address_name="대전 테스트동 1")
        self.references = [{"terminalid": "EXP_TEST_A", "terminalnm": "가온복합"},
                           {"terminalid": "EXP_TEST_B", "terminalnm": "가온복합"}]
        def payload(url, **kwargs):
            if "kakao.com" in url:
                return {"documents": [self.place], "meta": {"is_end": True}}
            if "ExpBusInfo" in url:
                return envelope(self.references)
            return envelope([{"terminalid": "INTER_TEST", "terminalnm": "가온복합", "cityname": "대전광역시"},
                             {"terminalid": "OTHER_CITY", "terminalnm": "가온복합", "cityname": "부산광역시"}])
        self.client.request.side_effect = payload
        stops, warnings = nearby_stops("BUS", self.point, transport=self.service)
        self.assertEqual(warnings, [])
        self.assertEqual({stop["external_id"] for stop in stops}, {"EXP_TEST_A", "EXP_TEST_B", "INTER_TEST"})
        self.assertEqual(len(stops), 3)
        # Different labels collapsing to the same normalized name remain ambiguous.
        cache.clear()
        self.references[1]["terminalnm"] = "가온복합(별도정류장)"
        stops, _ = nearby_stops("BUS", self.point, transport=self.service)
        self.assertEqual([stop["external_id"] for stop in stops], ["INTER_TEST"])

    def test_selected_bus_kind_routes_only_to_its_provider_and_rejects_wrong_adapter(self):
        start = LocationDTO(name="출발", location_type="TERMINAL", provider="TAGO_EXPRESS_BUS", external_id="TEST1")
        end = start.model_copy(update={"name": "도착", "external_id": "TEST2"})
        query = RouteQueryDTO(origin=start, destination=end, allowed_modes=["BUS"], departure_at=datetime.now(UTC))
        self.assertEqual(eligible_providers(query), ["TAGO_EXPRESS_BUS"])
        self.assertEqual(TagoAdapter("synthetic", EXPRESS_BUS).reference(start), "TEST1")
        with self.assertRaises(AdapterFailure):
            TagoAdapter("synthetic", TRAIN).reference(start)
        end.provider = "TAGO_INTERCITY_BUS"
        self.assertEqual(eligible_providers(query), [])


class StopLookupApiTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.url = reverse("transport-stop-search")

    def test_auth_csrf_and_coordinate_validation_before_provider_calls(self):
        with patch("transport.views.nearby_stops") as lookup:
            self.assertEqual(APIClient().post(self.url, {"mode": "RAIL", "coordinate": {}}, format="json").status_code, 401)
            csrf = APIClient(enforce_csrf_checks=True)
            csrf.force_login(self.user)
            self.assertEqual(csrf.post(self.url, {}, format="json").status_code, 403)
            for body in ({"mode": "BOAT", "coordinate": {}}, {"mode": "RAIL", "coordinate": {"latitude": 91, "longitude": 127}},
                         {"mode": "RAIL", "coordinate": {"latitude": "NaN", "longitude": 127}}):
                self.assertEqual(self.client.post(self.url, body, format="json").status_code, 400)
            lookup.assert_not_called()

    def test_no_store_and_safe_provider_errors(self):
        body = {"mode": "RAIL", "coordinate": {"latitude": 37.3, "longitude": 127}}
        with patch("transport.views.nearby_stops", return_value=([], [])):
            response = self.client.post(self.url, body, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"], [])
        self.assertIn("no-store", response["Cache-Control"])
        with patch("transport.views.nearby_stops", side_effect=AdapterFailure("AUTH_ERROR", message="secret diagnostic")):
            response = self.client.post(self.url, body, format="json")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret diagnostic", str(response.data))
        self.assertIn("no-store", response["Cache-Control"])
