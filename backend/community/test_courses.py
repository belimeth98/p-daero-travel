from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from destinations.models import City, Destination
from trips.models import Trip
from .models import Post, SharedCourse


class CourseTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="author15", nickname="여행자")
        cls.reader = get_user_model().objects.create_user(username="reader15", nickname="독자")
        cls.city = City.objects.create(country_id="KR", name_ko="가상시", city_key="testcity", timezone="Asia/Seoul")
        cls.trip = Trip.objects.create(user=cls.owner, title="비밀 여행", duration_days=3, base_currency_id="KRW")
        cls.trip.cities.create(city=cls.city, visit_order=1)
        for i, kind in enumerate(["VISIT", "FLIGHT", "MOVE", "ACTIVITY", "VISIT"], 1):
            cls.trip.itineraries.create(city=cls.city, title="비밀 이름", private_note="비밀 메모",
                day_index=2, end_day_index=2, sort_order=i, kind=kind, is_fixed=True,
                status="CANCELLED" if i == 5 else "VISITED", local_start_time="10:00", local_end_time="11:00",
                start_timezone=cls.city.timezone, end_timezone=cls.city.timezone)
        cls.base = "/api/v1/courses/"
        cls.preview = f"/api/v1/trips/{cls.trip.pk}/course-preview/"
        cls.payload = {"trip_id": cls.trip.pk, "body": "테스트", "title": "추천 일정"}

    def setUp(self):
        self.client.force_login(self.owner)
        self.options = {"copy_request_key": str(uuid4()), "start_date": "2027-01-01"}

    def publish(self):
        response = self.client.post(self.base, self.payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotIn("비밀", str(response.data))
        self.course = response.data
        self.url = self.base + str(self.course["id"]) + "/"
        self.post = "/api/v1/posts/" + str(self.course["post_id"]) + "/"
        self.client.force_login(self.reader)

    def copy(self, status=201, **kwargs):
        res = self.client.post(self.url + "copies/", {**self.options, **kwargs}, format="json")
        self.assertEqual(res.status_code, status, res.data)
        return res.data

    def test_preview_selection_and_ownership(self):
        preview = self.client.get(self.preview).data
        self.assertEqual(len(preview["items"]), 2)
        self.assertNotIn("비밀", str(preview))
        self.payload["itinerary_ids"] = [preview["items"][1]["itinerary_id"]]
        self.publish()
        self.assertEqual(len(self.course["items"]), 1)
        self.assertEqual(self.client.get(self.preview).status_code, 404)
        self.assertEqual(self.client.post(self.base, self.payload, format="json").status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.get(self.base + "?sort=popular&country_code=KR&search=가상").data["count"], 1)
        self.assertEqual(self.client.get(self.base).data["results"][0]["place_count"], 1)
        self.copy(401)

    def test_author_cannot_import_their_own_course(self):
        self.publish()
        self.client.force_login(self.owner)
        trips = Trip.objects.count()
        self.copy(400)
        self.assertEqual(Trip.objects.count(), trips)

    def test_isolation_time_and_idempotency(self):
        self.publish()
        self.trip.itineraries.all().delete()
        data = self.copy()
        copy = Trip.objects.get(pk=data["id"], user=self.reader)
        self.assertEqual(self.copy(200)["id"], copy.pk)
        self.copy(409, title="다른 제목")
        self.assertEqual(copy.status, "DRAFT")
        self.assertTrue(copy.routes_need_recalculation)
        self.assertEqual(list(copy.itineraries.values_list("kind", flat=True)), ["VISIT", "ACTIVITY"])
        first = copy.itineraries.first()
        self.assertEqual(first.start_at.isoformat(), "2027-01-02T01:00:00+00:00")
        self.assertEqual(first.status, "PLANNED")
        self.assertFalse(first.private_note or first.is_fixed)
        self.assertFalse(copy.checklist.exists() or copy.expenses.exists())
        self.assertEqual(self.client.get(f"/api/v1/trips/{copy.pk}/checklist-summary/").data["source_course_id"],
                         self.course["id"])

    def test_copy_keeps_the_shared_course_length_on_every_read(self):
        # TC-014: 가져온 여행의 일차 수가 읽을 때마다 같아야 한다. 원본을 나중에 줄여도 이미 가져온 사본은 바뀌지 않는다.
        self.publish()
        data = self.copy()
        copy_url = f"/api/v1/trips/{data['id']}/"
        self.assertEqual(data["duration_days"], 3)
        self.assertEqual(self.course["duration_days"], 3)
        for _ in range(3):
            self.assertEqual(self.client.get(copy_url).data["duration_days"], 3)
        Trip.objects.filter(pk=self.trip.pk).update(duration_days=1)
        self.assertEqual(self.client.get(copy_url).data["duration_days"], 3)
        self.assertEqual(self.copy(200)["duration_days"], 3)
        self.assertEqual(self.client.get(self.url).data["duration_days"], 3)

    def test_expired_place_is_redacted_after_publication_without_affecting_existing_copy(self):
        place = Destination.objects.create(provider="WIKIDATA", external_id="Q999999999",
                                           name="합성 전망대", city=self.city)
        self.trip.itineraries.filter(sort_order=1).update(destination=place)
        self.publish()
        self.assertEqual(self.course["items"][0]["title"], place.name)
        saved = self.copy()
        place.expires_at = timezone.now()
        place.save(update_fields=["expires_at"])
        self.client.logout()
        detail = self.client.get(self.url).data
        self.assertNotIn(place.name, str(detail))
        self.assertIsNone(detail["items"][0]["destination_id"])
        self.assertEqual(detail["items"][1], self.course["items"][1])
        self.assertFalse(detail["can_copy"])
        self.client.force_login(self.reader)
        self.copy(400, copy_request_key=str(uuid4()))
        self.assertEqual(self.copy(200)["id"], saved["id"])
        self.assertEqual(Trip.objects.filter(user=self.reader).count(), 1)

    def test_course_blocks_new_copy_while_its_city_is_disabled(self):
        self.publish()
        City.objects.filter(pk=self.city.pk).update(is_enabled=False)
        self.assertFalse(self.client.get(self.url).data["can_copy"])
        self.copy(400)
        self.assertFalse(Trip.objects.filter(user=self.reader).exists())
        City.objects.filter(pk=self.city.pk).update(is_enabled=True)
        self.assertTrue(self.client.get(self.url).data["can_copy"])
        self.copy()

    def test_private_and_deleted_posts_keep_copies(self):
        self.publish()
        copy = self.copy(start_date=None)
        self.assertIsNone(copy["start_date"])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.patch(self.post, {"visibility": "PRIVATE"}, format="json").status_code, 200)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertIsNone(self.client.get(f"/api/v1/trips/{copy['id']}/checklist-summary/").data["source_course_id"])
        self.copy(404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.delete(self.post).status_code, 204)
        self.assertEqual(Trip.objects.get(pk=copy["id"]).itineraries.count(), 2)

    def test_deleted_original_withdraws_post(self):
        self.publish()
        copy = self.copy()
        self.trip.delete()
        self.assertEqual(self.client.get(self.post).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.copy(404)
        self.assertTrue(Trip.objects.filter(pk=copy["id"]).exists())

    def test_invalid_and_rollback(self):
        for args, expected in [({"expected_plan_version": 4}, 409), ({"itinerary_ids": [999]}, 400)]:
            self.assertEqual(self.client.post(self.base, {**self.payload, **args}, format="json").status_code, expected)
        self.assertFalse(Post.objects.exists())
        self.publish()
        SharedCourse.objects.get().items.last().delete()
        with patch("community.courses.CourseCopy.objects.create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.copy()
        self.assertFalse(Trip.objects.filter(user=self.reader).exists())
