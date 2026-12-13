from django.urls import reverse

from destinations.models import City, Country
from trips.models import FlightSchedule, Itinerary

from .test_trips import TripApiTestCase


class ManualFlightTests(TripApiTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        usa = Country.objects.create(code="US", name_ko="미국", default_currency=cls.krw)
        cls.la = City.objects.create(country=usa, city_key="la", name_ko="로스앤젤레스",
                                     timezone="America/Los_Angeles")

    def setUp(self):
        super().setUp()
        self.trip = self.create_trip(departure_city_id=self.tokyo.pk, city_ids=[self.la.pk, self.seoul.pk])
        self.url = reverse("trip-flight-list", args=[self.trip["id"]])

    def flight_detail(self, flight):
        return reverse("trip-flight-detail", args=[self.trip["id"], flight["id"]])

    def create_flight(self, **overrides):
        payload = {
            "city_id": self.tokyo.pk, "arrival_city_id": self.la.pk, "departure_airport": "HND",
            "arrival_airport": "LAX", "day_index": 2, "end_day_index": 1, "sort_order": 1,
            "local_start_time": "00:30", "local_end_time": "12:30", "expected_plan_version": 1,
            **overrides,
        }
        return self.client.post(self.url, payload, format="json")

    def test_date_line_flight_uses_utc_and_lists_as_fixed_itinerary(self):
        items_url = reverse("itinerary-list", args=[self.trip["id"]])
        response = self.client.post(items_url, {
            "title": "공항 방문", "city_id": self.la.pk, "day_index": 1, "sort_order": 1, "expected_plan_version": 1,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data["flight_id"])
        response = self.create_flight(estimated_amount="0", currency_code="JPY", expected_plan_version=2)
        self.assertEqual(response.status_code, 201, response.data)
        data = response.json()
        self.assertEqual(data["kind"], "FLIGHT")
        self.assertTrue(data["is_fixed"])
        self.assertEqual(data["start_timezone"], "Asia/Tokyo")
        self.assertEqual(data["end_timezone"], "America/Los_Angeles")
        self.assertEqual(data["start_date"], "2027-01-06")
        self.assertEqual(data["end_date"], "2027-01-05")
        self.assertEqual(data["start_at"], "2027-01-05T15:30:00Z")
        self.assertEqual(data["end_at"], "2027-01-05T20:30:00Z")
        self.assertEqual(data["duration_seconds"], 18000)
        self.assertEqual(data["estimated_amount"], "0.0000")
        self.assertEqual(data["currency_code"], "JPY")
        self.assertEqual(data["plan_version"], 3)
        self.assertNotEqual(data["id"], data["itinerary_id"])
        self.assertEqual(self.client.get(items_url).data["results"][1]["flight_id"], data["id"])
        result = self.client.get(self.flight_detail(data))
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["arrival_airport"], "LAX")
        itinerary = reverse("itinerary-detail", args=[self.trip["id"], data["itinerary_id"]])
        self.assertEqual(self.client.get(itinerary).data["kind"], "FLIGHT")
        self.assertEqual(self.client.delete(itinerary, HTTP_IF_MATCH='"3"').status_code, 400)
        self.assertEqual(self.client.patch(itinerary, {"is_fixed": False, "expected_plan_version": 3},
                                           format="json").status_code, 400)

    def test_invalid_times_city_currency_and_kind_leave_no_partial_schedule(self):
        trials = [
            ({"local_end_time": "03:00"}, "local_end_time"),
            ({"local_end_time": "07:30"}, "local_end_time"),
            ({"end_timezone": "Asia/Tokyo"}, "end_timezone"),
            ({"arrival_city_id": self.tokyo.pk}, "arrival_city_id"),
            ({"estimated_amount": "1000"}, "currency_code"),
            ({"kind": "MOVE"}, "kind"),
            ({"destination_id": 123}, "kind"),
        ]
        for overrides, field in trials:
            with self.subTest(field=field, overrides=overrides):
                response = self.create_flight(**overrides)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(field, response.data["error"]["fields"])
        self.assertFalse(Itinerary.objects.exists())
        self.assertFalse(FlightSchedule.objects.exists())
        self.assertEqual(self.client.get(self.trip_url(self.trip)).data["plan_version"], 1)

    def test_update_requires_version_and_confirmation_and_delete_cascades(self):
        response = self.create_flight(flight_number="TEST1")
        self.assertEqual(response.status_code, 201, response.data)
        url = self.flight_detail(response.data)
        patch = {"flight_number": "TEST2", "expected_plan_version": 2}
        self.assertEqual(self.client.patch(url, patch, format="json").status_code, 400)
        patch["confirm"] = True
        response = self.client.patch(url, patch, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["flight_number"], "TEST2")
        self.assertEqual(response.data["plan_version"], 3)
        self.assertEqual(self.client.patch(url, patch, format="json").status_code, 409)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"3"').status_code, 400)
        self.assertEqual(self.client.delete(f"{url}?confirm=true", HTTP_IF_MATCH='"3"').status_code, 204)
        self.assertFalse(Itinerary.objects.exists())
        self.assertFalse(FlightSchedule.objects.exists())

    def test_other_trips_and_members_cannot_access_a_flight(self):
        response = self.create_flight()
        self.assertEqual(response.status_code, 201, response.data)
        url = self.flight_detail(response.data)
        other_trip = self.create_trip()
        wrong_url = reverse("trip-flight-detail", args=[other_trip["id"], response.data["id"]])
        self.assertEqual(self.client.get(wrong_url).status_code, 404)
        self.assertEqual(self.client.delete(wrong_url, HTTP_IF_MATCH='"1"').status_code, 404)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.create_flight().status_code, 404)

    def test_city_and_departure_cannot_be_removed_from_existing_flight(self):
        response = self.create_flight()
        self.assertEqual(response.status_code, 201, response.data)
        city_url = reverse("trip-city-detail", args=[self.trip["id"], self.trip["cities"][0]["id"]])
        response = self.client.delete(city_url, HTTP_IF_MATCH='"2"')
        self.assertEqual(response.status_code, 400)
        self.assertIn("city_id", response.data["error"]["fields"])
        response = self.client.patch(self.trip_url(self.trip), {"departure_city_id": None, "expected_plan_version": 2},
                                     format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("departure_city_id", response.data["error"]["fields"])
        self.assertEqual(self.client.delete(self.trip_url(self.trip), HTTP_IF_MATCH='"2"').status_code, 204)
        self.assertFalse(FlightSchedule.objects.exists())

    def test_undated_flight_and_return_arrival_use_departure_city(self):
        response = self.client.patch(self.trip_url(self.trip), {"start_date": None, "expected_plan_version": 1},
                                     format="json")
        self.assertEqual(response.status_code, 200, response.data)
        response = self.create_flight(
            city_id=self.la.pk, arrival_city_id=self.tokyo.pk, departure_airport="LAX", arrival_airport="HND",
            day_index=1, end_day_index=2, expected_plan_version=2,
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data["duration_seconds"])
        self.assertIsNone(response.data["start_at"])
