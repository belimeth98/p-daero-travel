from types import SimpleNamespace
from unittest.mock import patch

from django.urls import reverse

from assistant.consult import kakao_confirms
from trips.models import Itinerary, Trip

from .test_trips import TripApiTestCase


def rows(*pairs):
    return SimpleNamespace(ok=True, data=[
        SimpleNamespace(external_id=pk, name=name, address="저장하지 않는 합성 주소",
                        provider="KAKAO_LOCAL") for pk, name in pairs])


class ManualPlaceLookupTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip()
        self.tid = self.trip["id"]
        self.items = f"/api/v1/trips/{self.tid}/itineraries/"
        fetch = patch("trips.place_lookup.KakaoLocalAdapter.fetch",
                      return_value=rows(("1234", "저장하지 않는 합성 이름")))
        self.fetch = fetch.start()
        self.addCleanup(fetch.stop)

    def body(self, **changes):
        return {"city_id": self.seoul.pk, "day_index": 1, "end_day_index": 1, "sort_order": 1,
                "expected_plan_version": Trip.objects.get(pk=self.tid).plan_version,
                "external_place": {"id": "1234", "query": "내가 친 검색어"}, **changes}

    def test_search_shows_live_results_and_stores_nothing(self):
        response = self.client.post(reverse("place-lookup", args=[self.tid]),
                                    {"city_id": self.seoul.pk, "query": "합성"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["results"][0]["map_url"], "https://place.map.kakao.com/1234")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertFalse(Itinerary.objects.exists())

    def test_picked_result_keeps_only_id_url_and_the_typed_name(self):
        response = self.client.post(self.items, self.body(), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        item = Itinerary.objects.get()
        self.assertEqual((item.title, item.kakao_place_id, item.kakao_place_url, item.google_place_id),
                         ("내가 친 검색어", "1234", "https://place.map.kakao.com/1234", None))
        self.assertNotIn("합성 이름", str(Itinerary.objects.values().get()))

    def test_editing_an_item_can_attach_a_result(self):
        body = self.body()
        del body["external_place"]
        created = self.client.post(self.items, {**body, "title": "점심"}, format="json").data
        response = self.client.patch(f"{self.items}{created['id']}/", {
            "expected_plan_version": created["plan_version"],
            "external_place": {"id": "1234", "query": "점심"}}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(Itinerary.objects.get().kakao_place_id, "1234")

    def test_unconfirmed_id_and_raw_fields_are_rejected(self):
        for changes in ({"external_place": {"id": "999", "query": "합성"}}, {"kakao_place_id": "1234"}):
            response = self.client.post(self.items, self.body(title="x", **changes), format="json")
            self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(Itinerary.objects.exists())


class KakaoConfirmationTests(TripApiTestCase):
    def confirm(self, *pairs):
        with patch("assistant.consult.KakaoLocalAdapter.fetch", return_value=rows(*pairs)):
            return kakao_confirms(self.seoul, "합성 해변")

    def test_id_is_returned_only_when_one_result_is_the_named_place(self):
        self.assertEqual(self.confirm(("1", "합성해변"), ("2", "합성해변 주차장")), "1")
        self.assertEqual(self.confirm(("3", "합성해변해수욕장")), "3")
        self.assertEqual(self.confirm(("3", "합성해변 카페"), ("4", "합성해변 주차장")), "3")
        self.assertIs(self.confirm(("4", "합성해변 주차장")), True)
        self.assertIs(self.confirm(("3", "합성해변 카페"), ("5", "합성해변 식당")), True)
        self.assertIs(self.confirm(("5", "다른 곳")), False)
