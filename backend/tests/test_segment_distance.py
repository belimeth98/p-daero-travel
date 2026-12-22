from unittest.mock import patch

from django.urls import reverse
from rest_framework import serializers

from common.dto import CoordinateDTO, LocationDTO
from integrations.adapters.domestic.kakao_local import KakaoLocalAdapter
from trips.models import Itinerary

from .test_trip_routes import TripRouteApiTestCase


def found(name, latitude, longitude, address="서울특별시 중구"):
    place = LocationDTO(name=name, location_type="PLACE", provider="KAKAO_LOCAL", external_id="1", address=address,
                        country_code="KR", timezone="Asia/Seoul",
                        coordinate=CoordinateDTO(latitude=latitude, longitude=longitude))
    return type("Result", (), {"ok": True, "data": [place]})()


class SegmentDistanceTests(TripRouteApiTestCase):
    def read(self, *results):
        url = reverse("trip-segment-distance", args=[self.trip["id"]])
        with patch.object(KakaoLocalAdapter, "fetch", side_effect=list(results)) as fetch:
            response = self.client.get(url, {"from_itinerary_id": self.start.pk, "to_itinerary_id": self.end.pk})
        return response, fetch

    def test_hidden_modes_follow_distance_thresholds(self):
        for latitude, hidden in ((37.55, ["RAIL", "BUS", "FLIGHT"]), (38.0, ["FLIGHT"]), (40.0, [])):
            with self.subTest(latitude=latitude):
                response, fetch = self.read(found("출발", 37.5, 127), found("도착", latitude, 127))
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(response.data["hidden_modes"], hidden)
                self.assertIn("no-store", response["Cache-Control"])
                self.assertEqual(fetch.call_args_list[0].args[0].text, f"{self.seoul.name_ko} 출발")

    def test_unconfirmed_place_hides_nothing(self):
        failed = type("Result", (), {"ok": False, "data": None})()
        for results in ((failed,), (found("전혀 다른 곳", 37.5, 127),), (found("출발", 37.5, 127, "부산광역시 중구"),)):
            with self.subTest(results=results[0]):
                response, _ = self.read(*results)
                self.assertEqual(response.data, {"distance_km": None, "hidden_modes": []})

    def test_overseas_itinerary_is_not_searched(self):
        Itinerary.objects.filter(pk=self.start.pk).update(city=self.tokyo)
        response, fetch = self.read()
        self.assertIsNone(response.data["distance_km"])
        fetch.assert_not_called()

    def search(self, body, *results):
        # Stop right after the query is built; providers are not part of these tests.
        with patch.object(KakaoLocalAdapter, "fetch", side_effect=list(results)) as fetch, \
                patch("transport.trip_routes.search_routes",
                      side_effect=serializers.ValidationError("searched")) as routes:
            response = self.client.post(self.search_url, body, format="json")
        return response, fetch, routes

    def body(self, **query):
        return {"from_itinerary_id": self.start.pk, "to_itinerary_id": self.end.pk, "expected_plan_version": 1,
                **({"query": query} if query else {})}

    def test_route_search_uses_looked_up_coordinates_of_the_exact_name(self):
        lot = found("출발 주차장", 36.0, 127)
        lot.data += found("출발", 37.5, 127).data
        _, fetch, routes = self.search(self.body(), lot, found("도착", 37.6, 127))
        query = routes.call_args.args[0]
        self.assertEqual(float(query.origin.coordinate.latitude), 37.5)
        self.assertEqual(float(query.destination.coordinate.latitude), 37.6)
        self.assertEqual(query.origin.name, "출발")
        self.assertEqual(fetch.call_count, 2)

    def test_route_search_without_a_match_asks_for_an_address(self):
        response, _, routes = self.search(self.body(), found("전혀 다른 곳", 37.5, 127), found("도착", 37.6, 127))
        self.assertEqual(response.status_code, 400)
        routes.assert_not_called()

    def test_chosen_locations_are_not_looked_up(self):
        place = {"name": "직접 고른 곳", "location_type": "COORDINATE",
                 "coordinate": {"latitude": 37.5, "longitude": 127}}
        response, fetch, routes = self.search(self.body(origin=place, destination={**place, "coordinate": {"latitude": 37.6, "longitude": 127}}))
        self.assertTrue(routes.called, getattr(response, "data", None))
        fetch.assert_not_called()

    def test_other_users_trip_is_not_found(self):
        self.client.force_login(self.other)
        response, fetch = self.read()
        self.assertEqual(response.status_code, 404)
        fetch.assert_not_called()
