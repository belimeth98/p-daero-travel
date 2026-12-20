from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from integrations.adapters.domestic.road import ROAD_POLICIES
from transport.models import RouteSegment
from trips.models import FlightSchedule, Itinerary, Trip

from .test_route_search import NOW, failed, route_option, successful, transport_stub
from .test_trips import TripApiTestCase


class TripRouteApiTestCase(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip()
        self.start = Itinerary.objects.create(trip_id=self.trip["id"], city=self.seoul, title="출발",
                                              day_index=1, end_day_index=1, sort_order=1,
                                              start_timezone=self.seoul.timezone, end_timezone=self.seoul.timezone)
        self.end = Itinerary.objects.create(trip_id=self.trip["id"], city=self.seoul, title="도착",
                                            day_index=1, end_day_index=1, sort_order=2,
                                            start_timezone=self.seoul.timezone, end_timezone=self.seoul.timezone)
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
        routes = self.client.get(reverse("trip-route-list", args=[self.trip["id"]]))
        self.assertEqual(routes.data["results"][0]["id"], response.data["id"])
        summary = self.client.get(reverse("trip-route-summary", args=[self.trip["id"]]))
        self.assertEqual(summary.data["cost"]["subtotal"], "0.0000")
        self.assertEqual(summary.data["missing_count"], 0)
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

    def test_tago_timeout_preserves_saved_route_and_retry_can_replace_it(self):
        body = self.selection_body()
        adapter = transport_stub({})
        adapter.search.side_effect = lambda _, query: self.rail(query, fare=0)
        with patch("transport.search.DomesticTransport", return_value=adapter):
            search = self.client.post(self.search_url, body, format="json")
            token = search.data["options"][0]["option_id"]
            saved = self.client.put(self.selection_url, {**body, "option_id": token}, format="json")
            self.assertEqual(saved.status_code, 200, saved.data)
            previous = RouteSegment.objects.values().get()
            body["expected_plan_version"] = 2

            def new_route(_, query):
                return self.rail(query, fare=1000)

            adapter.search.side_effect = new_route
            search = self.client.post(self.search_url, body, format="json")
            self.assertEqual(search.status_code, 200, search.data)
            selection = {**body, "option_id": search.data["options"][0]["option_id"]}
            timeout = failed("UPSTREAM_TIMEOUT")
            timeout.error.message = "synthetic-tago-detail"
            adapter.search.side_effect = lambda *_: timeout
            with self.assertLogs("django.request", level="ERROR") as logs:
                response = self.client.put(self.selection_url, selection, format="json")
            self.assertEqual(response.status_code, 504, response.data)
            self.assertNotIn("synthetic-tago-detail", response.content.decode())
            self.assertNotIn("synthetic-tago-detail", "\n".join(logs.output))
            self.assertEqual(RouteSegment.objects.values().get(), previous)
            self.assertEqual(Trip.objects.get(pk=self.trip["id"]).plan_version, 2)
            adapter.search.side_effect = new_route
            retry = self.client.put(self.selection_url, selection, format="json")
        self.assertEqual(retry.status_code, 200, retry.data)
        self.assertEqual(retry.data["id"], previous["id"])
        self.assertEqual(retry.data["amount"], "1000.0000")
        self.assertEqual(retry.data["plan_version"], 3)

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


class TripRouteReadTests(TripRouteApiTestCase):
    def setUp(self):
        super().setUp()
        self.list_url = reverse("trip-route-list", args=[self.trip["id"]])
        self.summary_url = reverse("trip-route-summary", args=[self.trip["id"]])

    def add_item(self, *, day_index=2, sort_order=1, **updates):
        params = {"day_index": day_index, "end_day_index": day_index, "sort_order": sort_order,
                  "city": self.seoul, "title": "추가 일정", "start_timezone": self.seoul.timezone,
                  "end_timezone": self.seoul.timezone, **updates}
        return Itinerary.objects.create(trip_id=self.trip["id"], **params)

    def save_segment(self, start, end, **updates):
        data = {"mode": "RAIL", "provider": "TAGO", "party_size_snapshot": 1, "query_fingerprint": "test",
                "status": "VALID", **updates}
        return RouteSegment.objects.create(from_itinerary=start, to_itinerary=end, **data)

    def test_summary_partial_totals_zero_stale_missing_and_group_currency(self):
        Trip.objects.filter(pk=self.trip["id"]).update(party_size=2)
        onward = self.add_item()
        evening = self.add_item(sort_order=2)
        final = self.add_item(sort_order=3)
        self.save_segment(self.start, self.end, distance_m=500, duration_sec=70, amount=0,
                          currency=self.krw, cost_status="PROVIDED", cost_basis="PER_PERSON", party_size_snapshot=2)
        self.save_segment(self.end, onward, distance_m=700, duration_sec=90, amount=200,
                          currency=self.krw, cost_status="PROVIDED", cost_basis="PER_PERSON", party_size_snapshot=2)
        self.save_segment(onward, evening, distance_m=9000, duration_sec=400, amount=1200, currency=self.krw,
                          cost_status="PROVIDED", cost_basis="GROUP", party_size_snapshot=2, status="STALE")
        response = self.client.get(self.summary_url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["segment_count"], 4)
        self.assertEqual((response.data["selected_count"], response.data["missing_count"],
                          response.data["stale_count"]), (3, 1, 1))
        self.assertEqual(response.data["distance_m"], {"subtotal": 1200, "known_count": 2, "unknown_count": 2})
        self.assertEqual(response.data["duration_sec"]["subtotal"], 160)
        self.assertEqual(response.data["cost"]["subtotal"], "400.0000")
        self.save_segment(evening, final, amount=150, currency=self.jpy, cost_status="PROVIDED",
                          cost_basis="PER_PERSON", party_size_snapshot=2)
        second_day = self.client.get(self.summary_url, {"day_index": 2}).data
        self.assertIsNone(second_day["cost"]["subtotal"])
        self.assertEqual(second_day["cost"]["unknown_count"], 2)
        first_day = self.client.get(self.list_url, {"day_index": 1}).data
        self.assertEqual(first_day["count"], 2)
        self.assertEqual(first_day["results"][0]["amount"], "0.0000")
        self.assertEqual(self.client.get(self.summary_url, {"day_index": 9}).status_code, 400)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.list_url).status_code, 404)
        self.assertEqual(self.client.get(self.summary_url).status_code, 404)

    def test_changed_itinerary_only_stales_adjacent_selections_and_new_item_displaces_pair(self):
        middle = self.add_item(day_index=1, sort_order=4)
        last = self.add_item()
        first_segment = self.save_segment(self.start, self.end)
        affected_segment = self.save_segment(self.end, middle)
        onward_segment = self.save_segment(middle, last)
        url = reverse("itinerary-detail", args=[self.trip["id"], self.start.pk])
        response = self.client.patch(url, {"private_note": "개인 메모", "expected_plan_version": 1}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        first_segment.refresh_from_db()
        self.assertEqual(first_segment.status, "VALID")
        url = reverse("itinerary-detail", args=[self.trip["id"], self.end.pk])
        response = self.client.patch(url, {
            "local_start_time": "12:00", "local_end_time": "13:00", "expected_plan_version": 2,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        for obj, expected in ((first_segment, "STALE"), (affected_segment, "STALE"), (onward_segment, "VALID")):
            obj.refresh_from_db()
            self.assertEqual(obj.status, expected)
        create_url = reverse("itinerary-list", args=[self.trip["id"]])
        response = self.client.post(create_url, {
            "city_id": self.seoul.pk, "title": "중간 추가", "day_index": 1, "sort_order": 3, "expected_plan_version": 3,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertFalse(RouteSegment.objects.filter(pk=affected_segment.pk).exists())
        response = self.client.patch(self.trip_url(self.trip), {"party_size": 3, "expected_plan_version": 4},
                                     format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["routes_need_recalculation"])
        onward_segment.refresh_from_db()
        self.assertEqual(onward_segment.status, "STALE")

    def test_summary_uses_flight_arrival_day_and_omits_flight_cost_and_expired_routes(self):
        flight = self.add_item(day_index=1, sort_order=3, end_day_index=2, kind="FLIGHT")
        FlightSchedule.objects.create(itinerary=flight, arrival_city=self.tokyo, departure_airport="ICN",
                                      arrival_airport="HND", estimated_amount=50000, currency=self.krw)
        last = self.add_item()
        self.save_segment(flight, last, duration_sec=100, amount=0, currency=self.krw,
                          cost_status="PROVIDED", cost_basis="GROUP")
        self.save_segment(self.start, self.end, expires_at=timezone.now() - timedelta(seconds=1))
        whole = self.client.get(self.summary_url).data
        self.assertEqual(whole["cost"]["subtotal"], "0.0000")
        self.assertEqual(whole["stale_count"], 1)
        first = self.client.get(self.list_url, {"day_index": 1}).data
        self.assertEqual(first["results"][0]["status"], "STALE")
        second = self.client.get(self.summary_url, {"day_index": 2}).data
        self.assertEqual(second["segment_count"], 1)
        self.assertEqual(second["duration_sec"]["subtotal"], 100)
