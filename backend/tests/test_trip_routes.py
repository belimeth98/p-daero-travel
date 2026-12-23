from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from records.models import Expense
from transport.models import RouteSegment
from transport.segments import invalidate_segments
from trips.models import FlightSchedule, Itinerary, Trip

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
        self.selection_url = reverse("trip-route-selection", args=[self.trip["id"]])

    def selection_body(self, **updates):
        return {
            "from_itinerary_id": self.start.pk, "to_itinerary_id": self.end.pk, "expected_plan_version": 1,
            "mode": "TRANSIT", "duration_min": 26, **updates,
        }


class TripRouteSelectionTests(TripRouteApiTestCase):
    def test_typed_route_is_saved_as_entered_with_a_new_version(self):
        response = self.client.put(self.selection_url,
                                   self.selection_body(transfer_count=0, note="202번"), format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual((response.data["provider"], response.data["mode"], response.data["duration_sec"],
                          response.data["transfer_count"], response.data["note"], response.data["status"]),
                         ("MANUAL", "TRANSIT", 1560, 0, "202번", "VALID"))
        self.assertEqual(response.data["plan_version"], 2)
        self.assertIn("no-store", response["Cache-Control"])

    def test_saving_again_replaces_every_value_of_an_earlier_selection(self):
        RouteSegment.objects.create(from_itinerary=self.start, to_itinerary=self.end, provider="TAGO", mode="RAIL",
                                    distance_m=900, schedule_snapshot={"service_number": "1"},
                                    party_size_snapshot=1, query_fingerprint="old")
        response = self.client.put(self.selection_url, self.selection_body(mode="CAR"), format="json")
        self.assertEqual(response.status_code, 200, response.data)
        segment = RouteSegment.objects.get()
        self.assertEqual((segment.provider, segment.mode, segment.distance_m, segment.schedule_snapshot,
                          segment.transfer_count, segment.note), ("MANUAL", "CAR", None, None, None, ""))

    def test_invalid_or_stale_requests_write_nothing(self):
        for changes, code in (({"duration_min": 0}, 400), ({"mode": "BOAT"}, 400), ({"note": "가" * 201}, 400),
                              ({"to_itinerary_id": self.start.pk}, 400), ({"expected_plan_version": 9}, 409)):
            with self.subTest(changes=changes):
                response = self.client.put(self.selection_url, self.selection_body(**changes), format="json")
                self.assertEqual(response.status_code, code, response.data)
        self.assertFalse(RouteSegment.objects.exists())

    def test_mode_outside_the_trip_setting_is_rejected(self):
        Trip.objects.filter(pk=self.trip["id"]).update(allowed_modes=["WALK"])
        response = self.client.put(self.selection_url, self.selection_body(), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(RouteSegment.objects.exists())

    def test_public_transport_codes_count_as_one_choice(self):
        Trip.objects.filter(pk=self.trip["id"]).update(allowed_modes=["BUS"])
        response = self.client.put(self.selection_url, self.selection_body(), format="json")
        self.assertEqual(response.status_code, 200, response.data)

    def test_owner_and_csrf_are_required(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.put(self.selection_url, self.selection_body(), format="json").status_code, 403)
        self.client.force_login(self.other)
        response = self.client.put(self.selection_url, self.selection_body(), format="json")
        self.assertEqual(response.status_code, 404)


class TripRouteFareTests(TripRouteApiTestCase):
    def test_typed_fare_is_saved_and_counted_as_the_expected_transport_cost(self):
        response = self.client.put(self.selection_url, self.selection_body(fare=3000), format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual((response.data["amount"], response.data["currency_code"]), ("3000.0000", "KRW"))
        url = f"/api/v1/trips/{self.trip['id']}/expense-summary/"
        summary = self.client.get(url).data
        self.assertEqual((summary["estimated_total"], summary["estimated_unknown_count"]), ("3000.0000", 0))
        self.assertEqual(summary["actual_total"], "3000.0000")
        # A fare for another party size is not counted.
        Trip.objects.filter(pk=self.trip["id"]).update(party_size=2)
        self.assertIsNone(self.client.get(url).data["estimated_total"])

    def save(self, **body):
        version = Trip.objects.get(pk=self.trip["id"]).plan_version
        response = self.client.put(self.selection_url, self.selection_body(expected_plan_version=version, **body),
                                   format="json")
        self.assertEqual(response.status_code, 200, response.data)

    def test_typed_fare_is_one_transport_expense_that_follows_the_selection(self):
        self.save(fare=3000)
        self.save(fare=4000)
        expense = Expense.objects.get()
        self.assertEqual((expense.label, expense.category, str(expense.spent_on), expense.converted_amount),
                         ("교통비", "TRANSPORT", self.trip["start_date"], 4000))
        self.save()
        self.assertFalse(Expense.objects.exists())

    def test_editing_or_deleting_an_itinerary_removes_the_fare_expense(self):
        for change in ("stale", "delete"):
            self.save(fare=3000)
            manual = Expense.objects.create(trip_id=self.trip["id"], label="직접", category="TRANSPORT",
                                            spent_on="2027-01-05", amount=1, currency_id="KRW", base_currency_id="KRW")
            trip = Trip.objects.get(pk=self.trip["id"])
            if change == "stale":
                invalidate_segments(trip, itinerary_id=self.end.pk)
            else:
                Itinerary.objects.get(pk=self.end.pk).delete()
            self.assertEqual(list(Expense.objects.values_list("pk", flat=True)), [manual.pk], change)
            manual.delete()

    def test_marking_a_stop_visited_keeps_the_fare_expense(self):
        self.save(fare=3000)
        url = f"/api/v1/trips/{self.trip['id']}/itineraries/{self.end.pk}/"
        for status in ("VISITED", "PLANNED"):
            version = Trip.objects.get(pk=self.trip["id"]).plan_version
            response = self.client.patch(url, {"status": status, "expected_plan_version": version}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(Expense.objects.get().amount, 3000, status)
        self.assertEqual(RouteSegment.objects.get().status, "STALE")

    def test_invalid_fare_writes_nothing(self):
        for fare in (-1, "1.5"):
            response = self.client.put(self.selection_url, self.selection_body(fare=fare), format="json")
            self.assertEqual(response.status_code, 400, fare)
        self.assertFalse(RouteSegment.objects.exists())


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
        self.save_segment(evening, final, amount=150, currency=self.jpy, cost_status="PROVIDED",
                          cost_basis="PER_PERSON", party_size_snapshot=2)
        second_day = self.client.get(self.summary_url, {"day_index": 2}).data
        self.assertNotIn("cost", second_day)
        first_day = self.client.get(self.list_url, {"day_index": 1}).data
        self.assertEqual(first_day["count"], 2)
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
        self.assertEqual(whole["stale_count"], 1)
        first = self.client.get(self.list_url, {"day_index": 1}).data
        self.assertEqual(first["results"][0]["status"], "STALE")
        second = self.client.get(self.summary_url, {"day_index": 2}).data
        self.assertEqual(second["segment_count"], 1)
        self.assertEqual(second["duration_sec"]["subtotal"], 100)
