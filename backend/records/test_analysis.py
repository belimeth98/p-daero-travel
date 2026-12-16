from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from destinations.models import City, Destination, Favorite
from transport.models import RouteSegment
from trips.models import Trip
from .models import VisitRecord


class AnalysisTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]
    personal = "/api/v1/accounts/me/travel-analysis/"
    midnight = datetime(2026, 1, 1, 15, tzinfo=timezone.utc)
    period = {"start_date": "2026-01-02", "end_date": "2026-01-02"}

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="ana", nickname="분석")
        cls.other = get_user_model().objects.create_user(username="other", nickname="타인")
        cls.city = City.objects.create(city_key="test", name_ko="가상 도시", timezone="Asia/Seoul", country_id="KR")
        cls.trip = Trip.objects.create(user=cls.user, title="여행", duration_days=3,
                                       start_date=date(2026, 1, 2), base_currency_id="KRW")
        cls.url = f"/api/v1/trips/{cls.trip.pk}/analysis/"
        cls.museum = Destination.objects.create(city=cls.city, provider="TOURAPI", external_id="1",
                                                name="박물관", category_code="CULTURE")
        cls.park = Destination.objects.create(city=cls.city, provider="TOURAPI", external_id="2",
                                              name="공원", category_code="ATTRACTION")

    def setUp(self):
        self.client.force_login(self.user)

    def stop(self, order, day=1, **kwargs):
        return self.trip.itineraries.create(city=self.city, day_index=day, end_day_index=day, sort_order=order,
            title="비공개", start_timezone="Asia/Seoul", end_timezone="Asia/Seoul", **kwargs)

    def route(self, a, b, **kwargs):
        return RouteSegment.objects.create(from_itinerary=a, to_itinerary=b, party_size_snapshot=1,
            mode="WALK", provider="SYNTHETIC", query_fingerprint="test", **kwargs)

    def visit(self, place=None, offset=0, zone="Asia/Seoul"):
        VisitRecord.objects.create(trip=self.trip, city=self.city, destination=place, place_label="비공개",
            visited_at=self.midnight + timedelta(seconds=offset), timezone=zone, note="비밀")

    def test_ownership_and_private_cache(self):
        self.visit(self.museum)
        for url in (self.url, self.personal):
            self.assertIn("no-store", self.client.get(url)["Cache-Control"])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get(self.personal).data["categories"], [])
        self.client.logout()
        for url in (self.url, self.personal):
            self.assertEqual(self.client.get(url).status_code, 401)

    def test_invalid_filters(self):
        for url in (self.url, self.personal):
            for query in ({"user_id": 1}, {"start_date": "bad"}, {"end_date": "2026-02-29"},
                          {"start_date": "2026-01-02", "end_date": "2026-01-01"},
                          {"start_date": ["2026-01-02", "2026-01-03"]}):
                self.assertEqual(self.client.get(url, query).status_code, 400)

    def test_full_and_zero_time(self):
        a = self.stop(1, start_at=self.midnight, end_at=self.midnight + timedelta(minutes=30))
        b = self.stop(2, kind="ACTIVITY", start_at=self.midnight + timedelta(hours=1),
                      end_at=self.midnight + timedelta(minutes=90))
        route = self.route(a, b, duration_sec=1200, distance_m=0)
        plan = self.client.get(self.url).data["planned"]
        self.assertEqual((plan["visit_count"], plan["activity_count"]), (1, 1))
        self.assertEqual(plan["movement_percent"], 25)
        self.assertEqual(plan["distance_m"]["subtotal"], 0)
        self.assertEqual(plan["stay_sec"]["subtotal"], 3600)
        route.duration_sec = 0
        route.save()
        self.assertEqual(self.client.get(self.url).data["planned"]["movement_percent"], 0)

    def test_missing_expired_cancelled_and_departure_day(self):
        a, b, c, d = self.stop(1), self.stop(2, status="CANCELLED"), self.stop(3, 2), self.stop(4, 2)
        self.stop(5, 3)
        self.route(a, b, distance_m=8888)
        self.route(a, c, distance_m=300)
        self.route(c, d, distance_m=4444, duration_sec=600, expires_at=datetime.now(timezone.utc))
        full = self.client.get(self.url).data["planned"]
        self.assertEqual((full["visit_count"], full["missing_count"], full["stale_count"]), (4, 1, 1))
        self.assertEqual(full["distance_m"], {"subtotal": 300, "known_count": 1, "unknown_count": 2})
        self.assertIsNone(full["duration_sec"]["subtotal"])
        self.assertIsNone(full["movement_percent"])
        first = self.client.get(self.url, self.period).data["planned"]
        self.assertEqual((first["segment_count"], first["distance_m"]["subtotal"]), (1, 300))
        self.trip.start_date = None
        self.trip.save()
        self.assertTrue(self.client.get(self.url, self.period).data["planned"]["undated_excluded"])
        self.assertEqual(self.client.get(self.url).data["planned"]["visit_count"], 4)

    def test_local_day_and_manual_places(self):
        self.visit(self.park, -1)
        self.visit(self.park, zone="America/New_York")
        self.visit(self.museum)
        self.visit(self.museum, 300)
        self.visit()
        self.visit(offset=86400)
        result = self.client.get(self.url, self.period)
        self.assertEqual(result.data["actual"], {
            "visit_count": 3, "place_count": 2, "distance_m": None, "duration_sec": None, "movement_percent": None})
        self.assertNotIn("비공개", result.content.decode())
        self.assertNotIn("비밀", result.content.decode())
        self.assertEqual(self.client.get(self.personal, self.period).data["visited_count"], 1)

    def test_preferences_distinct_per_source_ties_and_expiry(self):
        self.visit(self.museum)
        self.visit(self.museum)
        self.visit()
        Favorite.objects.create(user=self.user, destination=self.park)
        Favorite.objects.create(user=self.other, destination=self.museum)
        Favorite.objects.update(created_at=self.midnight)
        data = self.client.get(self.personal, self.period).data
        self.assertCountEqual(data["top_categories"], ["관광지", "문화시설"])
        self.assertEqual((data["visited_count"], data["favorite_count"]), (1, 1))
        Favorite.objects.create(user=self.user, destination=self.museum)
        self.assertEqual(self.client.get(self.personal).data["categories"][0]["total"], 2)
        Favorite.objects.update(created_at=self.midnight - timedelta(seconds=1))
        self.assertEqual(self.client.get(self.personal, self.period).data["favorite_count"], 0)
        self.museum.is_active = False
        self.museum.save()
        self.park.expires_at = datetime.now(timezone.utc)
        self.park.save()
        self.assertEqual(self.client.get(self.personal).data["categories"], [])
