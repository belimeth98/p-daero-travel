import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest import SkipTest
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TransactionTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from assistant.models import AIProposal
from destinations.models import City, Country, Currency, Destination
from transport.models import RouteSegment
from trips.models import Itinerary, Trip

from .transport_fixtures import NOW, route_option, successful, transport_stub


class SQLiteConcurrencyTests(TransactionTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if connection.vendor != "sqlite" or connection.is_in_memory_db():
            raise SkipTest("Run with a file-backed SQLite test database.")

    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="concurrent-owner")
        currency = Currency.objects.create(code="KRW", name="원", minor_units=0)
        country = Country.objects.create(code="KR", name_ko="한국", default_currency=currency)
        self.city = City.objects.create(country=country, city_key="seoul", name_ko="서울", timezone="Asia/Seoul")
        self.trip = Trip.objects.create(user=self.owner, title="동시성 테스트 여행", base_currency=currency,
                                        start_date="2027-01-05", duration_days=2)
        self.trip.cities.create(city=self.city, visit_order=1)
        Destination.objects.create(provider="TOURAPI", external_id="race-place", city=self.city, name="합성 장소")

    def logged_in_client(self):
        client = APIClient(raise_request_exception=False)
        client.force_login(self.owner)
        return client

    def create_proposal(self):
        body = {"request_type": "GENERATE", "expected_plan_version": 1}
        output = {"candidates": [{"changes": [{"action": "ADD", "ref": "D1", "day_index": 1, "sort_order": 1,
                                                "start": "10:00", "end": "11:00"}]}]}
        with patch("assistant.proposals.request_reply", return_value=json.dumps(output)):
            response = self.logged_in_client().post(reverse("ai-proposal-list", args=[self.trip.pk]),
                                                    body, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def hit(self, client, method, url, data, update, gate):
        matched = False

        def hold(execute, sql, params, many, context):
            nonlocal matched
            if not matched and sql.startswith(update):
                matched = True
                gate()
            return execute(sql, params, many, context)

        try:
            connection.ensure_connection()
            db = connection.connection
            with connection.execute_wrapper(hold):
                response = getattr(client, method)(url, data, format="json")
            self.assertTrue(matched, f"{method} {url} never reached its database write")
            return response, db
        finally:
            connection.close()

    def race(self, first, second):
        barrier = Barrier(2, timeout=8)
        first_client, second_client = self.logged_in_client(), self.logged_in_client()
        with ThreadPoolExecutor(max_workers=2) as executor:
            first_result = executor.submit(self.hit, first_client, *first, barrier.wait)
            second_result = executor.submit(self.hit, second_client, *second, barrier.wait)
            first_response, first_db = first_result.result(timeout=16)
            second_response, second_db = second_result.result(timeout=16)
        self.assertIsNot(first_db, second_db)
        return first_response, second_response

    def approval(self, proposal):
        return ("post", reverse("ai-proposal-approval", args=[self.trip.pk, proposal]),
                {"selected_key": "1", "expected_plan_version": 1}, 'UPDATE "trip"')

    def cancellation(self, proposal):
        return ("post", reverse("ai-proposal-cancellation", args=[self.trip.pk, proposal]), {},
                'UPDATE "ai_proposal"')

    def assert_plan(self, version, itinerary_count, proposal_status):
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.plan_version, version)
        self.assertEqual(self.trip.itineraries.count(), itinerary_count)
        self.assertEqual(self.trip.ai_proposals.get().status, proposal_status)

    def test_overlapping_identical_approvals_apply_once(self):
        proposal = self.create_proposal()
        first, second = self.race(self.approval(proposal), self.approval(proposal))
        self.assertEqual((first.status_code, second.status_code), (200, 200))
        self.assertEqual(first.json(), second.json())
        self.assert_plan(2, 1, AIProposal.Status.APPROVED)

    def test_approval_and_cancellation_commit_one_result(self):
        proposal = self.create_proposal()
        approval, cancellation = self.race(self.approval(proposal), self.cancellation(proposal))
        if approval.status_code == 200:
            self.assertEqual(cancellation.status_code, 409)
            self.assert_plan(2, 1, AIProposal.Status.APPROVED)
        else:
            self.assertEqual((approval.status_code, cancellation.status_code), (409, 200))
            self.assert_plan(1, 0, AIProposal.Status.CANCELLED)

    def test_same_version_itinerary_edit_and_route_save_conflict_once(self):
        start, end = [
            self.trip.itineraries.create(city=self.city, title=f"합성 일정 {order}", day_index=1, end_day_index=1,
                                         sort_order=order, start_timezone=self.city.timezone,
                                         end_timezone=self.city.timezone)
            for order in (1, 2)
        ]
        body = {"from_itinerary_id": start.pk, "to_itinerary_id": end.pk, "expected_plan_version": 1,
                "query": {"origin": {"name": "출발", "location_type": "STATION", "provider": "TAGO", "external_id": "A"},
                          "destination": {"name": "도착", "location_type": "STATION", "provider": "TAGO",
                                          "external_id": "B"}, "allowed_modes": ["RAIL"], "departure_at": NOW.isoformat()}}
        adapter = transport_stub({})
        adapter.search.side_effect = lambda _, query: successful([route_option(query, "train", mode="RAIL")])
        with patch("transport.search.DomesticTransport", return_value=adapter):
            search = self.logged_in_client().post(reverse("trip-route-search", args=[self.trip.pk]), body,
                                                 format="json")
            self.assertEqual(search.status_code, 200, search.data)
            body["option_id"] = search.data["options"][0]["option_id"]
            edit, selection = self.race(
                ("patch", reverse("itinerary-detail", args=[self.trip.pk, start.pk]),
                 {"local_start_time": "10:00", "local_end_time": "11:00", "expected_plan_version": 1}, 'UPDATE "trip"'),
                ("put", reverse("trip-route-selection", args=[self.trip.pk]), body, 'UPDATE "trip"'),
            )
        self.assertEqual(sorted((edit.status_code, selection.status_code)), [200, 409])
        self.trip.refresh_from_db()
        start.refresh_from_db()
        self.assertEqual(self.trip.plan_version, 2)
        self.assertEqual(RouteSegment.objects.count(), int(selection.status_code == 200))
        self.assertEqual(start.local_start_time is not None, edit.status_code == 200)

    def test_cancellation_returns_404_if_trip_is_deleted_before_its_write(self):
        proposal = self.create_proposal()
        ready, deleted = Event(), Event()

        def hold_cancellation():
            ready.set()
            self.assertTrue(deleted.wait(timeout=8))

        client = self.logged_in_client()

        def delete_trip():
            try:
                self.assertTrue(ready.wait(timeout=8))
                return client.delete(reverse("trip-detail", args=[self.trip.pk]), HTTP_IF_MATCH='"1"')
            finally:
                connection.close()
                deleted.set()

        with ThreadPoolExecutor(max_workers=2) as executor:
            cancelling = executor.submit(self.hit, self.logged_in_client(), *self.cancellation(proposal),
                                         hold_cancellation)
            deleting = executor.submit(delete_trip)
            self.assertEqual(deleting.result(timeout=16).status_code, 204)
            response, _ = cancelling.result(timeout=16)
        self.assertEqual(response.status_code, 404)
        self.assertFalse(AIProposal.objects.filter(pk=proposal).exists())
