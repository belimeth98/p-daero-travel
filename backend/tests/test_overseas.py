import os
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from django.test import SimpleTestCase

from common.dto import ApiResultDTO, CoordinateDTO, LocationDTO, PlaceDTO, RouteQueryDTO, TransportOptionDTO
from common.enums import ErrorCode, Mode, VerificationStatus
from integrations.adapters.domestic.common import JsonClient
from integrations.adapters.overseas.places import GooglePlacesAdapter, PlaceQuery
from integrations.adapters.overseas.registry import build_registry
from integrations.adapters.overseas.routes import GoogleRoutesAdapter
from integrations.policies import DataUse


def location(name, country="SG"):
    return LocationDTO(name=name, country_code=country, location_type="COORDINATE",
                       coordinate=CoordinateDTO(latitude=1.25, longitude=103.25))


def query(country="SG", **fields):
    return RouteQueryDTO(origin=location("합성 출발", country), destination=location("합성 도착", country), **fields)


def sample_place():
    return {"id": "demo_1", "displayName": {"text": "합성 장소"}, "formattedAddress": "테스트 주소",
            "addressComponents": [{"types": ["country"], "shortText": "SG"}],
            "location": {"latitude": 1.25, "longitude": 103.25}, "primaryType": "park",
            "types": ["park"], "reviews": ["excluded"], "photos": ["excluded"]}


class OverseasTests(SimpleTestCase):
    def setUp(self):
        self.http = Mock()
        self.places = GooglePlacesAdapter("synthetic-key", client=self.http)

    def directions(self, mode, row, request=None, **options):
        self.http.request.return_value = {"routes": [row]}
        adapter = GoogleRoutesAdapter("synthetic-key", mode, client=self.http, **options)
        result = adapter.fetch(request or query())
        return ApiResultDTO[list[TransportOptionDTO]].model_validate_json(result.model_dump_json())

    def test_text_search_filters_country_and_excludes_sensitive_payload(self):
        wrong = sample_place()
        wrong["addressComponents"][0]["shortText"] = "US"
        self.http.request.return_value = {"places": [sample_place(), wrong]}
        result = self.places.fetch(PlaceQuery("SG", text="공원"))
        parsed = ApiResultDTO[list[PlaceDTO]].model_validate_json(result.model_dump_json())
        self.assertTrue(parsed.ok)
        self.assertEqual(len(parsed.data), 1)
        self.assertEqual(parsed.data[0].location.coordinate.longitude, 103.25)
        self.assertNotIn("excluded", result.model_dump_json())
        self.assertNotIn("synthetic-key", result.model_dump_json())
        sent = self.http.request.call_args
        self.assertTrue(sent.args[0].endswith(":searchText"))
        self.assertEqual(sent.kwargs["body"]["textQuery"], "공원")
        self.assertNotIn("*", sent.kwargs["headers"]["X-Goog-FieldMask"])

    def test_nearby_and_details_have_distinct_request_shapes(self):
        self.http.request.return_value = {"places": []}
        result = self.places.fetch(PlaceQuery("SG", center=location("합성").coordinate, radius_m=50))
        self.assertEqual(result.data, [])
        self.assertEqual(self.http.request.call_args.kwargs["body"]["locationRestriction"]["circle"]["radius"], 50)
        self.http.request.return_value = sample_place()
        result = self.places.fetch(PlaceQuery("SG", place_id="demo_1"))
        self.assertTrue(result.ok)
        self.assertIsNone(self.http.request.call_args.kwargs["body"])
        self.assertNotIn("places.", self.http.request.call_args.kwargs["headers"]["X-Goog-FieldMask"])

    def test_bad_request_does_not_call_provider(self):
        for item in [PlaceQuery("SG"), PlaceQuery("SG", place_id="../other"), PlaceQuery("KR", text="장소"),
                     PlaceQuery("US", text="a", place_id="b"), PlaceQuery("TW", text="a", limit=21)]:
            self.assertEqual(self.places.fetch(item).error.code, ErrorCode.INVALID_REQUEST)
        self.http.request.assert_not_called()

    def test_empty_and_malformed_results_are_distinct(self):
        self.http.request.return_value = {}
        self.assertEqual(self.places.fetch(PlaceQuery("JP", text="공원")).data, [])
        for response in ({"places": None}, {"places": [{}]}, {"places": [{"id": 1}]}, {"unexpected": []}):
            self.http.request.return_value = response
            self.assertEqual(self.places.fetch(PlaceQuery("SG", text="테스트")).error.code, ErrorCode.INVALID_RESPONSE)
        self.assertEqual(self.directions(Mode.CAR, {"duration": "-1s"}).error.code, ErrorCode.INVALID_RESPONSE)

    def test_car_geometry_is_opt_in_and_geojson_is_lng_lat(self):
        row = {"duration": "30.1s", "distanceMeters": 200, "polyline": {"geoJsonLinestring": {
            "type": "LineString", "coordinates": [[103.2, 1.2], [103.3, 1.3]]}}}
        self.assertIsNone(self.directions(Mode.CAR, row).data[0].geometry)
        self.assertNotIn("polyline", self.http.request.call_args.kwargs["headers"]["X-Goog-FieldMask"])
        car = self.directions(Mode.CAR, row, include_geometry=True).data[0]
        self.assertEqual(car.geometry[0].longitude, 103.2)
        self.assertEqual(car.duration_sec, 31)
        self.assertEqual(self.http.request.call_args.kwargs["body"]["travelMode"], "DRIVE")

    def test_transit_walking_fallback_and_missing_steps(self):
        row = {"duration": "101s", "distanceMeters": 120, "legs": [{"steps": [{"travelMode": "WALK"}]}]}
        option = self.directions(Mode.TRANSIT, row).data[0]
        self.assertEqual(option.mode, Mode.WALK)
        self.assertEqual(option.verification_status, VerificationStatus.WALK_ONLY)
        self.assertEqual(option.costs, [])
        del row["legs"]
        self.assertEqual(self.directions(Mode.TRANSIT, row).data[0].verification_status, VerificationStatus.PARTIAL)

    def test_missing_zero_fractional_fares_and_transfer_count(self):
        stop = {"name": "합성 정류장", "location": {"latLng": {"latitude": 1.3, "longitude": 103.1}}}
        ride = {"travelMode": "TRANSIT", "transitDetails": {
            "transitLine": {"vehicle": {"type": "BUS"}, "nameShort": "T1"},
            "stopDetails": {"departureStop": stop, "arrivalStop": stop}}}
        row = {"duration": "900s", "distanceMeters": 2900, "legs": [{"steps": [ride, {"travelMode": "WALK"}, ride]}]}
        first = self.directions(Mode.TRANSIT, row).data[0]
        self.assertIsNone(first.costs[0].amount)
        self.assertEqual(first.transfer_count, 1)
        self.assertEqual(first.legs[0].mode, Mode.BUS)
        money = {"currencyCode": "SGD", "units": "0"}
        row["travelAdvisory"] = {"transitFare": money}
        self.assertEqual(self.directions(Mode.TRANSIT, row).data[0].costs[0].amount, Decimal("0"))
        money["nanos"] = 450000000
        self.assertEqual(self.directions(Mode.TRANSIT, row).data[0].costs[0].amount, Decimal("0.45"))
        money["nanos"] = 1000000000
        self.assertEqual(self.directions(Mode.TRANSIT, row).error.code, ErrorCode.INVALID_RESPONSE)

    def test_japan_transit_disallowed_modes_and_cross_border(self):
        for mode, request in [(Mode.TRANSIT, query("JP")), (Mode.CAR, query(allowed_modes=[Mode.WALK])),
                              (Mode.WALK, query("KR")), (Mode.FLIGHT, query()),
                              (Mode.CAR, RouteQueryDTO(origin=location("출발"), destination=location("도착", "TW")))]:
            self.assertEqual(self.directions(mode, {}, request).error.code, ErrorCode.UNSUPPORTED_MODE)
        self.http.request.assert_not_called()
        self.assertTrue(self.directions(Mode.WALK, {"duration": "30s"}, query("JP")).ok)

    def test_place_id_and_arrival_deadline(self):
        request = query(arrival_deadline=datetime(2030, 3, 5, 12, tzinfo=UTC))
        request.origin = LocationDTO(name="합성", location_type="PLACE", country_code="SG",
                                     provider="GOOGLE_PLACES", external_id="demo_1")
        self.directions(Mode.TRANSIT, {"duration": "30s"}, request)
        body = self.http.request.call_args.kwargs["body"]
        self.assertEqual(body["origin"], {"placeId": "demo_1"})
        self.assertIn("arrivalTime", body)
        self.assertNotIn("departureTime", body)

    def test_registry_no_key_or_unapproved_storage(self):
        with patch.dict(os.environ, {"GOOGLE_MAPS_SERVER_KEY": ""}):
            registry = build_registry(client=self.http)
        places, policy = registry.resolve("GOOGLE_PLACES")
        self.assertTrue(policy.allows("external_id", DataUse.PERSIST))
        self.assertFalse(policy.allows("name", DataUse.PERSIST))
        self.assertEqual(places.fetch(PlaceQuery("SG", text="공원")).error.code, ErrorCode.AUTH_ERROR)
        for mode in ("CAR", "WALK", "TRANSIT"):
            routes, policy = registry.resolve("GOOGLE_ROUTES:" + mode)
            self.assertFalse(policy.allows("geometry", DataUse.PERSIST))
            self.assertFalse(policy.allows("distance_m", DataUse.AI_EXPORT))
            self.assertFalse(routes.fetch(query()).ok)
        self.http.request.assert_not_called()

    def test_errors_contain_no_upstream_url_key_or_body(self):
        opener = Mock()
        adapter = GooglePlacesAdapter("synthetic-key", client=JsonClient(opener=opener))
        for failure, code in [(HTTPError("private", 429, "private", {}, None), ErrorCode.RATE_LIMITED),
                              (TimeoutError("private"), ErrorCode.UPSTREAM_TIMEOUT)]:
            opener.open.side_effect = failure
            result = adapter.fetch(PlaceQuery("IT", text="테스트"))
            self.assertEqual(result.error.code, code)
            self.assertTrue(result.error.retryable)
            self.assertNotIn("private", result.model_dump_json())
            self.assertNotIn("synthetic-key", result.model_dump_json())
