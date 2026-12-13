from django.urls import reverse
from django.utils import timezone

from destinations.models import Destination

from .test_trips import TripApiTestCase


class DestinationItineraryTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip(city_ids=[self.seoul.pk, self.tokyo.pk])
        self.url = reverse("itinerary-list", args=[self.trip["id"]])
        self.place = Destination.objects.create(provider="TOURAPI", external_id="synthetic-place",
                                                name="합성 관광지", city=self.seoul)

    def request_item(self, **overrides):
        payload = {"destination_id": self.place.pk, "city_id": self.seoul.pk, "day_index": 1,
                   "sort_order": 1, "expected_plan_version": 1, **overrides}
        return self.client.post(self.url, payload, format="json")

    def test_catalog_place_defaults_to_approved_title_and_marks_route_dirty(self):
        response = self.request_item()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["title"], self.place.name)
        self.assertEqual(response.data["destination_id"], self.place.pk)
        self.assertEqual(response.data["plan_version"], 2)
        self.assertNotIn("external_id", response.data)
        self.assertTrue(self.client.get(self.trip_url(self.trip)).data["routes_need_recalculation"])

    def test_rejects_expired_unapproved_and_different_city_places(self):
        response = self.request_item(city_id=self.tokyo.pk)
        self.assertEqual(response.status_code, 400)
        self.assertIn("destination_id", response.data["error"]["fields"])
        self.place.expires_at = timezone.now()
        self.place.save(update_fields=["expires_at"])
        self.assertEqual(self.request_item().status_code, 400)
        self.place.expires_at = None
        self.place.provider = "UNKNOWN"
        self.place.save(update_fields=["expires_at", "provider"])
        self.assertEqual(self.request_item().status_code, 400)
        self.assertEqual(self.client.get(self.trip_url(self.trip)).data["plan_version"], 1)
        self.assertEqual(self.client.get(self.url).data["count"], 0)

    def test_manual_title_required_and_existing_item_can_be_updated_after_catalog_expiry(self):
        response = self.request_item(destination_id=None)
        self.assertEqual(response.status_code, 400)
        self.assertIn("title", response.data["error"]["fields"])
        response = self.request_item(title="개인 일정명")
        self.assertEqual(response.status_code, 201, response.data)
        self.place.is_active = False
        self.place.save(update_fields=["is_active"])
        url = reverse("itinerary-detail", args=[self.trip["id"], response.data["id"]])
        response = self.client.patch(url, {"private_note": "위치 확인", "expected_plan_version": 2}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["title"], "개인 일정명")
        response = self.client.patch(url, {"destination_id": None, "expected_plan_version": 3}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(response.data["destination_id"])
