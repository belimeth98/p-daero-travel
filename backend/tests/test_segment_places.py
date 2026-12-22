from unittest.mock import patch

from django.urls import reverse

from common.dto import CoordinateDTO, LocationDTO
from integrations.adapters.domestic.kakao_local import KakaoLocalAdapter
from trips.models import Itinerary

from .test_trip_routes import TripRouteApiTestCase


def found(name, latitude, longitude, address="서울특별시 중구"):
    place = LocationDTO(name=name, location_type="PLACE", provider="KAKAO_LOCAL", external_id="1", address=address,
                        country_code="KR", timezone="Asia/Seoul",
                        coordinate=CoordinateDTO(latitude=latitude, longitude=longitude))
    return type("Result", (), {"ok": True, "data": [place]})()


class SegmentPlacesTests(TripRouteApiTestCase):
    def read(self, *results):
        url = reverse("trip-segment-places", args=[self.trip["id"]])
        with patch.object(KakaoLocalAdapter, "fetch", side_effect=list(results)) as fetch:
            response = self.client.get(url, {"from_itinerary_id": self.start.pk, "to_itinerary_id": self.end.pk})
        return response, fetch

    def test_returns_the_exactly_named_places(self):
        lot = found("출발 주차장", 36.0, 127)
        lot.data += found("출발", 37.5, 127).data
        response, fetch = self.read(lot, found("도착", 37.6, 127))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["origin"], {"name": "출발", "latitude": 37.5, "longitude": 127.0})
        self.assertEqual(response.data["destination"]["latitude"], 37.6)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(fetch.call_args_list[0].args[0].text, f"{self.seoul.name_ko} 출발")

    def test_unconfirmed_place_is_left_empty(self):
        failed = type("Result", (), {"ok": False, "data": None})()
        for result in (failed, found("전혀 다른 곳", 37.5, 127), found("출발", 37.5, 127, "부산광역시 중구")):
            with self.subTest(result=result):
                response, _ = self.read(result, found("도착", 37.6, 127))
                self.assertIsNone(response.data["origin"])
                self.assertIsNotNone(response.data["destination"])

    def test_overseas_itinerary_is_not_searched(self):
        Itinerary.objects.filter(pk=self.start.pk).update(city=self.tokyo)
        response, fetch = self.read(found("도착", 37.6, 127))
        self.assertIsNone(response.data["origin"])
        self.assertEqual(fetch.call_count, 1)

    def test_other_users_trip_is_not_found(self):
        self.client.force_login(self.other)
        response, fetch = self.read()
        self.assertEqual(response.status_code, 404)
        fetch.assert_not_called()
