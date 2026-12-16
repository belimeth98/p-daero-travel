"""Cross-app checks using sessions, CSRF and synthetic places only."""
from uuid import uuid4

from rest_framework.test import APIClient

from destinations.models import Destination
from .test_trips import TripApiTestCase


class CatalogJourneyTests(TripApiTestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.login_as(self.user)
        self.places = [
            Destination.objects.create(
                provider="WIKIDATA", external_id=f"Q9999999{i}", name=f"가상 시설 {i}",
                city=self.tokyo, category_code="CULTURE",
            ) for i in range(3)
        ]
        trip = self.create_trip(start_date="2026-01-05", city_ids=[self.tokyo.pk])
        self.tid = trip["id"]
        self.path = self.trip_url(trip)
        self.recommend = "/api/v1/destinations/recommendations/?country_code=JP"

    def login_as(self, user):
        self.client.force_login(user)
        token = self.client.get("/api/v1/auth/csrf/").cookies["csrftoken"].value
        self.client.credentials(HTTP_X_CSRFTOKEN=token)

    def post(self, path, **payload):
        result = self.client.post(path, payload, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        return result.data

    def test_preference_favorite_and_visits_recalculate_with_user_and_deletion(self):
        first, second, third = self.places
        profile = self.client.patch("/api/v1/accounts/me/travel-profile/",
                                    {"preferred_categories": ["CULTURE"]}, format="json")
        self.assertEqual(profile.status_code, 200, profile.data)
        favorite = f"/api/v1/destinations/{first.pk}/favorite/"
        self.assertEqual(self.client.put(favorite).status_code, 200)
        visits = self.path + "visits/"
        for hour in (10, 11):
            self.post(visits, city_id=self.tokyo.pk, destination_id=second.pk,
                      place_label="개인 방문명", visited_at=f"2026-01-05T{hour}:00",
                      timezone="Asia/Tokyo", note="비공개 메모")
        results = self.client.get(self.recommend).data["results"]
        self.assertEqual([(r["id"], r["score"]) for r in results], [(third.pk, 5)])
        self.assertEqual(len(results[0]["reasons"]), 3)
        self.assertNotIn("개인 방문명", str(results))
        self.assertNotIn("비공개 메모", str(results))
        self.login_as(self.other)
        self.assertEqual(self.client.get(visits).status_code, 404)
        self.assertEqual([r["score"] for r in self.client.get(self.recommend).data["results"]], [0, 0, 0])
        self.login_as(self.user)
        for row in self.client.get(visits).data["results"]:
            self.assertEqual(self.client.delete(f"{visits}{row['id']}/").status_code, 204)
        self.assertEqual([r["score"] for r in self.client.get(self.recommend).data["results"]], [4, 4])
        self.assertEqual(self.client.delete(favorite).status_code, 204)
        self.assertEqual([r["score"] for r in self.client.get(self.recommend).data["results"]], [3, 3, 3])

    def test_public_course_preserves_destination_but_excludes_private_trip_data(self):
        place = self.places[0]
        plan = self.post(self.path + "itineraries/", destination_id=place.pk, city_id=self.tokyo.pk,
                         title="비공개 일정명", private_note="비공개 메모", day_index=1, sort_order=1,
                         expected_plan_version=1)
        self.post(self.path + "expenses/", label="비공개 식사", category="FOOD",
                  spent_on="2026-01-05", amount="1200", currency_code="JPY", itinerary_id=plan["id"])
        self.post(self.path + "visits/", place_label="비공개 방문명", destination_id=place.pk,
                  city_id=self.tokyo.pk, itinerary_id=plan["id"], timezone="Asia/Tokyo",
                  visited_at="2026-01-05T11:00")
        payload = dict(trip_id=self.tid, title="도쿄 산책", body="공개 소개", itinerary_ids=[plan["id"]])
        stale = self.client.post("/api/v1/courses/", {**payload, "expected_plan_version": plan["plan_version"]},
                                 format="json")
        self.assertEqual(stale.status_code, 409)
        preview = self.client.get(self.path + "course-preview/").data
        self.assertNotIn("비공개", str(preview))
        course = self.post("/api/v1/courses/", expected_plan_version=preview["plan_version"], **payload)
        self.login_as(self.other)
        url = f"/api/v1/courses/{course['id']}/"
        public = self.client.get(url).data
        self.assertNotIn("비공개", str(public))
        self.assertEqual(public["items"][0]["title"], place.name)
        copy = self.post(url + "copies/", copy_request_key=str(uuid4()))
        path = self.trip_url(copy)
        self.assertNotEqual(copy["id"], self.tid)
        item = self.client.get(path + "itineraries/").data["results"][0]
        self.assertEqual(item["destination_id"], place.pk)
        self.assertFalse(item["private_note"])
        for resource in ("expenses/", "visits/"):
            self.assertEqual(self.client.get(self.path + resource).status_code, 404)
            self.assertEqual(self.client.get(path + resource).data["count"], 0)
        self.login_as(self.user)
        self.assertEqual(self.client.get(path).status_code, 404)
