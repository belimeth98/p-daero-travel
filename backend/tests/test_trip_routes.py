from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.urls import reverse
from rest_framework.test import APIClient

from integrations.adapters.domestic.road import ROAD_POLICIES
from transport.models import RouteSegment
from trips.models import Itinerary, Trip

from .test_route_search import NOW, route_option, successful, transport_stub
from .test_trips import TripApiTestCase


class TripRouteApiTestCase(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip()
        self.start = Itinerary.objects.create(trip_id=self.trip["id"], city=self.seoul, title="출발",
                                              day_index=1, end_day_index=1, sort_order=1)
        self.end = Itinerary.objects.create(trip_id=self.trip["id"], city=self.seoul, title="도착",
                                            day_index=1, end_day_index=1, sort_order=2)
        self.search_url = reverse("trip-route-search", args=[self.trip["id"]])
        self.selection_url = reverse("trip-route-selection", args=[self.trip["id"]])

    def selection_body(self, **updates):
        return {
            "from_itinerary_id": self.start.pk, "to_itinerary_id": self.end.pk, "expected_plan_version": 1,
            "query": {
                "origin": {"name": "출발역", "location_type": "STATION", "provider": "TAGO", "external_id": "A"},
                "destination": {"name": "도착역", "location_type": "STATION", "provider": "TAGO", "external_id": "B"},
                "allowed_modes": ["RAIL"], "departure_at": NOW.isoformat(),
            }, **updates,
        }

    def rail(self, query, **changes):
        return successful([route_option(query, "train", mode="RAIL", **changes)])


class TripRouteSelectionTests(TripRouteApiTestCase):
    def test_requery_and_save_neutral_snapshot_with_zero_fare_and_new_version(self):
        def fetch(provider, query):
            self.assertEqual(provider, "TAGO_TRAIN")
            return self.rail(query, fare=0, geometry=[{"latitude": 37, "longitude": 127}])

        adapter = transport_stub({})
        adapter.search.side_effect = fetch
        body = self.selection_body()
        with patch("transport.search.DomesticTransport", return_value=adapter):
            result = self.client.post(self.search_url, body, format="json")
            self.assertEqual(result.status_code, 200, result.data)
            self.assertFalse(RouteSegment.objects.exists())
            self.assertEqual(result.data["plan_version"], 1)
            token = result.data["options"][0]["option_id"]
            response = self.client.put(self.selection_url, {**body, "option_id": token, "amount": "999999"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["plan_version"], 2)
        self.assertEqual(response.data["amount"], "0.0000")
        self.assertEqual(response.data["status"], "VALID")
        self.assertEqual(response.data["schedule_snapshot"]["departure_location"], {"external_id": "A"})
        self.assertEqual(adapter.search.call_count, 2)
        self.assertFalse(Trip.objects.get(pk=self.trip["id"]).routes_need_recalculation)
        self.assertEqual(self.client.put(self.selection_url, {**body, "option_id": token}, format="json").status_code, 409)

    def test_changed_expired_or_tampered_candidate_never_persists(self):
        body = self.selection_body()
        adapter = transport_stub({})
        adapter.search.side_effect = lambda _, query: self.rail(query, fare=0)
        with patch("transport.search.DomesticTransport", return_value=adapter):
            result = self.client.post(self.search_url, body, format="json")
            token = result.data["options"][0]["option_id"]
            with patch("transport.trip_routes.TOKEN_AGE_SECONDS", -1):
                response = self.client.put(self.selection_url, {**body, "option_id": token}, format="json")
            self.assertEqual(response.data["error"]["code"], "OPTION_CHANGED")
            response = self.client.put(self.selection_url, {**body, "option_id": f"{token}x"}, format="json")
            self.assertEqual(response.status_code, 409)
            self.assertEqual(adapter.search.call_count, 1)
            adapter.search.side_effect = lambda _, query: self.rail(query, fare=100)
            response = self.client.put(self.selection_url, {**body, "option_id": token}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"]["code"], "OPTION_CHANGED")
        self.assertFalse(RouteSegment.objects.exists())
        self.assertEqual(Trip.objects.get(pk=self.trip["id"]).plan_version, 1)

    def test_road_selection_stores_only_user_conditions_and_provider(self):
        body = self.selection_body(query={
            "origin": {"name": "출발지", "location_type": "COORDINATE",
                       "coordinate": {"latitude": 37.5, "longitude": 127}},
            "destination": {"name": "도착지", "location_type": "COORDINATE",
                            "coordinate": {"latitude": 37.6, "longitude": 127}},
            "allowed_modes": ["CAR"], "efficiency_km_per_l": "15",
        })
        adapter = transport_stub({}, {"KAKAO_MOBILITY": ROAD_POLICIES["KAKAO_MOBILITY"]})
        adapter.search.side_effect = lambda _, query: successful([
            route_option(query, "car", provider="KAKAO_MOBILITY", mode="CAR", fare=3500, has_schedule=False,
                         distance_m=12345, external_ref="do-not-store"),
        ], "KAKAO_MOBILITY")
        with patch("transport.search.DomesticTransport", return_value=adapter):
            result = self.client.post(self.search_url, body, format="json")
            token = result.data["options"][0]["option_id"]
            response = self.client.put(self.selection_url, {**body, "option_id": token}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        segment = RouteSegment.objects.get()
        for field in ("amount", "cost_components", "duration_sec", "distance_m", "external_ref", "fetched_at"):
            self.assertIsNone(getattr(segment, field))
        self.assertEqual(segment.fuel_estimate_inputs["efficiency_km_per_l"], "15")
        self.assertEqual(segment.status, "UNVERIFIED")

    def test_foreign_pair_and_csrf_are_rejected_and_cancelled_items_do_not_break_adjacency(self):
        browser = APIClient(enforce_csrf_checks=True)
        browser.force_login(self.user)
        body = self.selection_body()
        self.assertEqual(browser.post(self.search_url, body, format="json").status_code, 403)
        csrf = browser.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
        self.end.sort_order = 3
        self.end.save(update_fields=["sort_order"])
        middle = Itinerary.objects.create(trip_id=self.trip["id"], city=self.seoul, title="중간",
                                          day_index=1, end_day_index=1, sort_order=2)
        another = self.create_trip()
        foreign = Itinerary.objects.create(trip_id=another["id"], city=self.seoul, title="다른 일정",
                                           day_index=1, end_day_index=1, sort_order=1)
        self.assertEqual(self.client.post(self.search_url, body, format="json").status_code, 400)
        self.assertEqual(self.client.post(self.search_url, {**body, "to_itinerary_id": foreign.pk},
                                          format="json").status_code, 404)
        middle.status = "CANCELLED"
        middle.save(update_fields=["status"])
        adapter = transport_stub({})
        adapter.search.side_effect = lambda _, query: self.rail(query)
        with patch("transport.search.DomesticTransport", return_value=adapter):
            response = browser.post(self.search_url, body, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 200, response.data)
        browser.force_login(self.other)
        csrf = browser.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
        self.assertEqual(browser.post(self.search_url, body, format="json", HTTP_X_CSRFTOKEN=csrf).status_code, 404)

    def test_plan_change_during_requery_preserves_existing_state(self):
        body = self.selection_body()
        adapter = transport_stub({})
        adapter.search.side_effect = lambda _, query: self.rail(query, fare=Decimal("0"))
        with patch("transport.search.DomesticTransport", return_value=adapter):
            result = self.client.post(self.search_url, body, format="json")
            token = result.data["options"][0]["option_id"]

            def update_plan(_, query):
                Trip.objects.filter(pk=self.trip["id"]).update(plan_version=2)
                return self.rail(query, fare=Decimal("0"))

            adapter.search.side_effect = update_plan
            response = self.client.put(self.selection_url, {**body, "option_id": token}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertFalse(RouteSegment.objects.exists())

    def test_fixed_deadline_cannot_be_loosened(self):
        self.end.is_fixed = True
        self.end.start_at = NOW + timedelta(minutes=45)
        self.end.end_at = NOW + timedelta(hours=1)
        self.end.save(update_fields=["is_fixed", "start_at", "end_at"])
        body = self.selection_body()
        body["query"]["arrival_deadline"] = (NOW + timedelta(hours=1)).isoformat()
        response = self.client.post(self.search_url, body, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("arrival_deadline", response.data["error"]["fields"])
