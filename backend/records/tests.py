import os
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from destinations.models import City, Destination
from trips.models import Trip, Itinerary
from .models import Expense, VisitRecord
from .packing import similar_keys


class RecordsTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="test-record", nickname="테스트")
        cls.other = get_user_model().objects.create_user(username="test-other", nickname="다른회원")
        cls.city = City.objects.create(country_id="KR", city_key="test", name_ko="테스트", timezone="Asia/Seoul")
        cls.trip = Trip.objects.create(user=cls.user, title="합성 여행", duration_days=2,
                                       budget="10000", base_currency_id="KRW")
        cls.item = Itinerary.objects.create(trip=cls.trip, city=cls.city, title="합성 일정", day_index=1,
            end_day_index=1, sort_order=1, start_timezone="Asia/Seoul", end_timezone="Asia/Seoul")
        cls.root = f"/api/v1/trips/{cls.trip.pk}/"
        cls.expenses = cls.root + "expenses/"
        cls.visits = cls.root + "visits/"
        cls.food = dict(label="점심", category="FOOD", spent_on="2026-01-01", amount="2.50", currency_code="USD")
        cls.visit = dict(place_label="합성 장소", city_id=cls.city.pk, visited_at="2026-01-01T12:00",
                         timezone="Asia/Seoul", itinerary_id=cls.item.pk)

    def setUp(self):
        self.client.force_authenticate(self.user)

    def test_similar_packing_items_are_added_once(self):
        labels = ["두꺼운 외투", "방한 외투", "얇은 겉옷", "가벼운 겉옷", "장갑·목도리", "장갑", "목도리", "립밤·보습제", "보습제"]
        response = self.client.post(f"/api/v1/trips/{self.trip.pk}/checklist/bulk-add/",
                                    {"items": [{"label": label} for label in labels]}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual([row["label"] for row in response.data["items"]], ["두꺼운 외투", "장갑·목도리", "립밤·보습제"])

    def test_single_item_does_not_hide_the_other_half_of_a_pair(self):
        self.assertFalse(similar_keys("목도리") <= similar_keys("장갑"))
        self.assertFalse(similar_keys("장갑·목도리") <= similar_keys("장갑"))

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
        for url in [self.expenses, self.visits, self.root + "expense-summary/"]:
            self.assertEqual(self.client.get(url).status_code, 404)
        own = Trip.objects.create(user=self.other, title="다른 여행", duration_days=1, base_currency_id="USD")
        for slug, body in (("expenses", self.food), ("visits", self.visit)):
            response = self.client.post(f"/api/v1/trips/{own.pk}/{slug}/",
                                        dict(body, itinerary_id=self.item.pk), format="json")
            self.assertEqual(response.status_code, 400)

    def test_partial_total_manual_rate_rounding_and_delete(self):
        summary = self.root + "expense-summary/"
        a = self.client.post(self.expenses, dict(self.food, amount="100", currency_code="KRW"), format="json")
        self.assertEqual(a.data["rate_source"], "SAME_CURRENCY")
        b = self.client.post(self.expenses, self.food, format="json")
        partial = self.client.get(summary).data
        self.assertEqual(partial["unconverted_items"], [b.data["id"]])
        self.assertIsNone(partial["remaining"])
        url = self.expenses + str(b.data["id"]) + "/"
        fixed = self.client.patch(url, {"manual_rate": "1301"}, format="json")
        self.assertEqual(fixed.data["converted_amount"], "3253.0000")
        self.assertEqual(self.client.get(summary).data["remaining"], "6647.0000")
        self.client.patch(url, {"note": "수정"}, format="json")
        self.assertEqual(self.client.get(url).data["rate_source"], "MANUAL")
        self.assertEqual(self.client.patch(url, {"manual_rate": None}, format="json").data["converted_amount"], None)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(summary).data["actual_total"], "100.0000")

    def test_currency_lock_and_version(self):
        body = dict(self.food, expected_plan_version=1)
        self.assertEqual(self.client.post(self.expenses, body, format="json").status_code, 201)
        self.assertEqual(self.client.post(self.expenses, body, format="json").status_code, 409)
        result = self.client.patch(self.root, {"base_currency_code": "USD", "expected_plan_version": 2}, format="json")
        self.assertEqual(result.status_code, 400)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.plan_version, 2)
        self.assertEqual(self.trip.base_currency_id, "KRW")

    def test_reject_invalid_money(self):
        for change in ({"amount": "-1"}, {"currency_code": "KRW"}, {"manual_rate": 0},
                       {"amount": "2.555"}, {"converted_amount": "0"}, {"manual_rate": "invalid"},
                       {"amount": "99999999999999.99"}):
            self.assertEqual(self.client.post(self.expenses, {**self.food, **change}, format="json").status_code, 400)
        self.assertFalse(Expense.objects.exists())

    def test_dst_gap_and_future(self):
        for instant in ("2025-03-09T02:30", "2025-11-02T01:30", "2099-03-01T12:00"):
            data = dict(self.visit, visited_at=instant, timezone="America/New_York")
            self.assertEqual(self.client.post(self.visits, data, format="json").status_code, 400)

    def test_period_matches_list_summary_and_rejects_reversed_dates(self):
        for day in ("2026-01-01", "2026-01-02", "2026-01-03"):
            body = dict(self.food, spent_on=day, amount="5", currency_code="KRW")
            self.client.post(self.expenses, body, format="json")
        summary = self.root + "expense-summary/"
        filters = {"start_date": "2026-01-01", "end_date": "2026-01-02"}
        self.assertEqual(self.client.get(self.expenses, filters).data["count"], 2)
        response = self.client.get(summary, filters)
        self.assertEqual(response.data["actual_total"], "10.0000")
        self.assertIsNone(response.data["remaining"])
        self.assertEqual(self.client.get(summary).data["remaining"], "9985.0000")
        for url in (self.expenses, summary):
            self.assertEqual(self.client.get(url, dict(filters, start_date="2026-01-03")).status_code, 400)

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

    @patch.dict(os.environ, {"GOOGLE_MAPS_SERVER_KEY": "synthetic"})
    @patch("integrations.adapters.domestic.common.JsonClient.request")
    def test_saved_google_places_are_located_only_when_the_map_opens(self, lookup):
        city = City.objects.create(country_id="JP", city_key="jp-saved", name_ko="합성", timezone="Asia/Tokyo")
        stops = [Itinerary.objects.create(city=city, trip=self.trip, title="개인 일정", google_place_id=f"synthetic-{i}",
                 day_index=1, end_day_index=1, sort_order=i, start_timezone=city.timezone,
                 end_timezone=city.timezone) for i in [2, 3]]
        lookup.side_effect = lambda url, **kwargs: {
            "id": url.rsplit("/", 1)[1], "displayName": {"text": "합성 장소"},
            "location": {"latitude": 35, "longitude": 139},
            "addressComponents": [{"types": ["country"], "shortText": "JP"}]}
        url = self.root + "map/"
        self.assertEqual(self.client.get(url).data["stops"], [])
        lookup.assert_not_called()
        data = self.client.get(url, {"places": 1}).data
        self.assertEqual([p["id"] for p in data["stops"]], [s.pk for s in stops])
        self.assertEqual(data["connections"], [{"from_id": stops[0].pk, "to_id": stops[1].pk}])
        self.assertEqual(data["unresolved"], 0)
        self.assertNotIn("개인 일정", str(data))
        self.assertEqual(Itinerary.objects.filter(pk__in=[s.pk for s in stops], destination=None).count(), 2)
        lookup.side_effect = None
        lookup.return_value = {"error": {}}
        data = self.client.get(url, {"places": 1}).data
        self.assertEqual((data["stops"], data["unresolved"]), ([], 2))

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

    @patch("records.rates.JsonClient.request")
    def test_reference_only(self, lookup):
        url = "/api/v1/exchange-rates/"
        params = dict(from_currency="USD", to_currency="USD", requested_date="2026-01-10")
        self.assertEqual(self.client.get(url, params).data["rate"], "1")
        lookup.assert_not_called()
        params["to_currency"] = "KRW"
        lookup.return_value = dict(date="2026-01-09", base="USD", quote="KRW", rate=1234.56)
        result = self.client.get(url, params)
        self.assertEqual(result.data["rate_date"], "2026-01-09")
        self.assertFalse(result.data["can_persist"])
        self.assertIn("no-store", result["Cache-Control"])
        lookup.return_value["base"] = "JPY"
        self.assertFalse(self.client.get(url, params).data["available"])
