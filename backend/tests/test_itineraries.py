from django.urls import reverse

from destinations.models import City, Country
from trips.models import Itinerary

from .test_trips import TripApiTestCase


class ItineraryTests(TripApiTestCase):
    def itinerary_url(self, trip, pk=None):
        if pk is None:
            return reverse("itinerary-list", args=[trip["id"]])
        return reverse("itinerary-detail", args=[trip["id"], pk])

    def payload(self, **overrides):
        return {"title": "저녁 산책", "city_id": self.seoul.pk, "day_index": 1, "sort_order": 1,
                "expected_plan_version": 1, **overrides}

    def add_item(self, trip, **overrides):
        response = self.client.post(self.itinerary_url(trip), self.payload(**overrides), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.json()

    def test_create_filter_update_and_delete(self):
        trip = self.create_trip()
        first = self.add_item(trip, local_start_time="10:00", local_end_time="11:30",
                              trip_city_id=trip["cities"][0]["id"], private_note="개인 메모")
        second = self.add_item(trip, day_index=2, expected_plan_version=2)
        self.assertEqual(first["start_at"], "2027-01-05T01:00:00Z")
        self.assertEqual(first["end_at"], "2027-01-05T02:30:00Z")
        self.assertEqual(first["start_date"], "2027-01-05")
        self.assertEqual(first["end_day_index"], 1)
        self.assertEqual(first["start_timezone"], "Asia/Seoul")
        self.assertIsNone(second["start_at"])
        response = self.client.get(self.itinerary_url(trip), {"day_index": 2})
        self.assertEqual([item["id"] for item in response.data["results"]], [second["id"]])
        url = self.itinerary_url(trip, first["id"])
        response = self.client.patch(url, {"status": "VISITED", "expected_plan_version": 3}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "VISITED")
        self.assertEqual(response.data["plan_version"], 4)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"4"').status_code, 400)
        self.assertEqual(self.client.delete(f"{url}?confirm=true", HTTP_IF_MATCH='"4"').status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_invalid_times_slots_and_city_links_rollback_version(self):
        trip = self.create_trip()
        other_trip = self.create_trip()
        for overrides, field in (
            ({"day_index": 4}, "day_index"),
            ({"day_index": 2, "end_day_index": 1}, "end_day_index"),
            ({"local_start_time": "19:00", "local_end_time": "13:00"}, "local_end_time"),
            ({"city_id": self.tokyo.pk}, "city_id"),
            ({"trip_city_id": other_trip["cities"][0]["id"]}, "trip_city_id"),
            ({"start_timezone": "Asia/Tokyo"}, "start_timezone"),
            ({"kind": "FLIGHT"}, "kind"),
        ):
            with self.subTest(field=field):
                response = self.client.post(self.itinerary_url(trip), self.payload(**overrides), format="json")
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(field, response.data["error"]["fields"])
        first = self.add_item(trip, is_fixed=True)
        response = self.client.post(self.itinerary_url(trip), self.payload(expected_plan_version=2), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("sort_order", response.data["error"]["fields"])
        url = self.itinerary_url(trip, first["id"])
        self.assertEqual(self.client.patch(url, {"title": "새 제목", "expected_plan_version": 2},
                                           format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"title": "새 제목", "expected_plan_version": 2, "confirm": True},
                                           format="json").status_code, 200)

    def test_dst_missing_and_ambiguous_local_times(self):
        country = Country.objects.create(code="US", name_ko="미국", default_currency=self.krw)
        city = City.objects.create(country=country, city_key="ny", name_ko="뉴욕", timezone="America/New_York")
        spring = self.create_trip(start_date="2027-03-14", city_ids=[city.pk])
        fall = self.create_trip(start_date="2027-11-07", city_ids=[city.pk])
        for trip, time, field in ((spring, "02:30", "local_start_time"), (fall, "01:30", "start_utc_offset_minutes")):
            response = self.client.post(self.itinerary_url(trip), self.payload(
                city_id=city.pk, local_start_time=time, local_end_time="03:30",
            ), format="json")
            self.assertEqual(response.status_code, 400)
            self.assertIn(field, response.data["error"]["fields"])
        item = self.add_item(fall, city_id=city.pk, local_start_time="01:30", local_end_time="03:30",
                             start_utc_offset_minutes=-300)
        self.assertEqual(item["start_at"], "2027-11-07T06:30:00Z")

    def test_trip_date_updates_retime_or_preserve_entire_plan_on_conflict(self):
        trip = self.create_trip()
        item = self.add_item(trip, day_index=3, local_start_time="10:00", local_end_time="11:00")
        url = self.trip_url(trip)
        response = self.client.patch(url, {"duration_days": 2, "expected_plan_version": 2}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("itineraries", response.data["error"]["fields"])
        self.assertEqual(self.client.get(url).data["duration_days"], 3)
        response = self.client.patch(url, {"start_date": "2027-02-01", "expected_plan_version": 2}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.client.get(self.itinerary_url(trip, item["id"])).data["start_at"], "2027-02-03T01:00:00Z")

    def test_validate_detects_overlap_and_reports_unverified_data(self):
        trip = self.create_trip()
        first = self.add_item(trip, local_start_time="10:00", local_end_time="11:00")
        second = self.add_item(trip, sort_order=2, local_start_time="10:30", local_end_time="11:30",
                               expected_plan_version=2)
        third = self.add_item(trip, sort_order=3, expected_plan_version=3)
        url = reverse("itinerary-validation", args=[trip["id"]])
        response = self.client.post(url, {"day_index": 1}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["conflicts"], [{"code": "TIME_OVERLAP", "itinerary_ids": [first["id"], second["id"]]}])
        self.assertIn({"code": "TIME_UNVERIFIED", "itinerary_id": third["id"]}, response.data["warnings"])
        self.assertIn({"code": "OPENING_HOURS_UNVERIFIED"}, response.data["warnings"])
        self.assertEqual(self.client.get(self.trip_url(trip)).data["plan_version"], 4)

    def test_owner_and_parent_are_checked_and_trip_delete_cascades(self):
        trip = self.create_trip(city_ids=[self.seoul.pk, self.tokyo.pk])
        other_trip = self.create_trip()
        visit = trip["cities"][0]["id"]
        item = self.add_item(trip, trip_city_id=visit)
        url = self.itinerary_url(other_trip, item["id"])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"1"').status_code, 404)
        city_url = reverse("trip-city-detail", args=[trip["id"], visit])
        self.assertEqual(self.client.delete(city_url, HTTP_IF_MATCH='"2"').status_code, 400)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.itinerary_url(trip)).status_code, 404)
        self.client.force_login(self.user)
        self.assertEqual(self.client.delete(self.trip_url(trip), HTTP_IF_MATCH='"2"').status_code, 204)
        self.assertFalse(Itinerary.objects.exists())
