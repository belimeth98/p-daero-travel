import os
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from destinations.models import City, Destination
from trips.models import Trip, Itinerary
from .models import VisitRecord


class RecordsTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="test-record", nickname="테스트")
        cls.other = get_user_model().objects.create_user(username="test-other", nickname="다른회원")
        cls.city = City.objects.create(country_id="KR", city_key="test", name_ko="테스트", timezone="Asia/Seoul")
        cls.trip = Trip.objects.create(user=cls.user, title="합성 여행", duration_days=2,
                                       base_currency_id="KRW")
        cls.item = Itinerary.objects.create(trip=cls.trip, city=cls.city, title="합성 일정", day_index=1,
            end_day_index=1, sort_order=1, start_timezone="Asia/Seoul", end_timezone="Asia/Seoul")
        cls.root = f"/api/v1/trips/{cls.trip.pk}/"
        cls.visits = cls.root + "visits/"
        cls.visit = dict(place_label="합성 장소", city_id=cls.city.pk, visited_at="2026-01-01T12:00",
                         timezone="Asia/Seoul", itinerary_id=cls.item.pk)

    def setUp(self):
        self.client.force_authenticate(self.user)

    def test_visit_time_is_optional(self):
        body = {k: v for k, v in self.visit.items() if k != "visited_at"}
        saved = self.client.post(self.visits, body, format="json")
        self.assertEqual(saved.status_code, 201, saved.data)
        self.assertIsNone(saved.data["visited_at"])
        cleared = self.client.post(self.visits, dict(self.visit, visited_at=None), format="json")
        self.assertEqual(cleared.status_code, 201, cleared.data)
        timed = self.client.post(self.visits, self.visit, format="json")
        self.assertEqual(timed.status_code, 201, timed.data)
        url = self.visits + str(timed.data["id"]) + "/"
        patched = self.client.patch(url, {"visited_at": None}, format="json")
        self.assertEqual(patched.status_code, 200, patched.data)
        self.assertIsNone(patched.data["visited_at"])
        analysis = self.client.get(self.root + "analysis/")
        self.assertEqual(analysis.status_code, 200, analysis.data)
        self.assertEqual(analysis.data["actual"]["visit_count"], 3)
        ranged = self.client.get(self.root + "analysis/", {"start_date": "2000-01-01", "end_date": "2000-12-31"})
        self.assertEqual(ranged.data["actual"]["visit_count"], 0)

    def test_visits_preserve_actual_record(self):
        saved = self.client.post(self.visits, self.visit, format="json")
        self.assertEqual(saved.status_code, 201, saved.data)
        self.assertEqual(saved.data["visited_at"], "2026-01-01T03:00:00Z")
        url = self.visits + str(saved.data["id"]) + "/"
        self.assertEqual(self.client.patch(url, {"note": "개인 기록"}, format="json").status_code, 200)
        self.item.delete()
        self.assertIsNone(self.client.get(url).data["itinerary_id"])
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(VisitRecord.objects.exists())

    def test_owner_and_itinerary(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.visits).status_code, 404)
        own = Trip.objects.create(user=self.other, title="다른 여행", duration_days=1, base_currency_id="USD")
        response = self.client.post(f"/api/v1/trips/{own.pk}/visits/",
                                    dict(self.visit, itinerary_id=self.item.pk), format="json")
        self.assertEqual(response.status_code, 400)

    def test_dst_gap_and_future(self):
        for instant in ("2025-03-09T02:30", "2025-11-02T01:30", "2099-03-01T12:00"):
            data = dict(self.visit, visited_at=instant, timezone="America/New_York")
            self.assertEqual(self.client.post(self.visits, data, format="json").status_code, 400)

    def test_recommendations_private_distinct_and_reversible(self):
        places = [Destination.objects.create(provider="TOURAPI", city=self.city, external_id=str(i),
                  name=f"테스트{i}", category_code=kind) for i, kind in enumerate(["CULTURE", "CULTURE", "ATTRACTION"])]
        url = "/api/v1/destinations/recommendations/"
        for _ in range(2):
            self.client.post(self.visits, dict(self.visit, destination_id=places[0].pk, note="비공개"), format="json")
        result = self.client.get(url).data["results"]
        self.assertEqual([p["id"] for p in result], [places[1].pk, places[2].pk])
        self.assertEqual(result[0]["score"], 1)
        self.assertIn("방문", result[0]["reasons"][0])
        self.assertNotIn("비공개", str(result))
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).data["count"], 3)
        self.client.force_authenticate(self.user)
        VisitRecord.objects.all().delete()
        self.assertFalse(any(p["personalized"] for p in self.client.get(url).data["results"]))

    @patch.dict(os.environ, {"GOOGLE_MAPS_SERVER_KEY": "synthetic"})
    @patch("integrations.adapters.domestic.common.JsonClient.request")
    def test_only_adjacent_catalog_stops_can_request_geometry(self, lookup):
        city = City.objects.create(country_id="JP", city_key="jp-sample", name_ko="합성", timezone="Asia/Tokyo")
        stops = []
        for i in [2, 3]:
            place = Destination.objects.create(provider="WIKIDATA", external_id=f"Q{i}", name=f"장소{i}",
                                               city=city, latitude=35, longitude=139+i/10)
            stops.append(Itinerary.objects.create(city=city, trip=self.trip, title="개인 일정", destination=place,
                day_index=1, end_day_index=1, sort_order=i, start_timezone=city.timezone, end_timezone=city.timezone))
        selection = {"from_id": stops[0].pk, "to_id": stops[1].pk}
        response = self.client.get(self.root + "map/").data
        self.assertEqual(response["connections"], [selection])
        self.assertNotIn("개인 일정", str(response))
        lookup.assert_not_called()
        url = self.root + "map/route/"
        body = dict(selection, mode="WALK")
        self.assertEqual(self.client.post(url, dict(body, from_id=self.item.pk), format="json").status_code, 400)
        lookup.assert_not_called()
        lookup.return_value = {"routes": [{"duration": "35s", "distanceMeters": 50, "warnings": ["주의"],
            "polyline": {"geoJsonLinestring": {"type": "LineString", "coordinates": [[139.2, 35], [139.3, 35]]}}}]}
        result = self.client.post(url, body, format="json")
        self.assertEqual(result.data["path"][0], {"lat": 35, "lng": 139.2})
        self.assertEqual(result.data["warnings"], ["주의"])
        self.assertIn("no-store", result["Cache-Control"])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(url, body, format="json").status_code, 404)
        self.assertEqual(lookup.call_count, 1)

    def test_map_only_public_overseas_centers(self):
        url = self.root + "map/"
        city = City.objects.create(country_id="JP", city_key="test-jp", name_ko="합성 도시",
                                   timezone="Asia/Tokyo", latitude=35, longitude=139)
        self.trip.cities.create(city=city, visit_order=1)
        result = self.client.get(url).data
        self.assertEqual(result["markers"][0]["city_id"], city.pk)
        self.assertEqual(result["routes"], [])
        self.assertEqual(self.client.get(url, {"day_index": 1}).data["markers"], [])
        self.assertEqual(self.client.get(url, {"day_index": 3}).status_code, 400)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
