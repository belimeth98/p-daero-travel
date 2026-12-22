from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from django.conf import settings
from django.urls import reverse
from rest_framework.test import APIClient

from common.dto import ApiResultDTO, CostDTO, ErrorDTO, ScheduleDTO, TransportOptionDTO
from integrations.adapters.domestic.road import ROAD_POLICIES
from integrations.adapters.domestic.tago import EXPRESS_BUS, TAGO_POLICY
from transport.search import search_routes

from .test_domestic_road import route_query
from .test_domestic_tago import scheduled_query
from .test_trips import TripApiTestCase


NOW = datetime(2027, 1, 5, tzinfo=UTC)


def route_option(query, option_id, *, provider="TAGO", mode="BUS", seconds=100, fare=0, transfers=0,
                 waiting=False, has_schedule=True, currency="KRW", **overrides):
    departure = query.departure_at or NOW
    schedule = ScheduleDTO(departure_location=query.origin, arrival_location=query.destination,
                           departure_at=departure, arrival_at=departure + timedelta(seconds=seconds))
    return TransportOptionDTO(
        option_id=option_id, provider=provider, mode=mode, requested_mode=mode, origin=query.origin,
        destination=query.destination, duration_sec=seconds, transfer_count=transfers, includes_waiting=waiting,
        schedule=schedule if has_schedule else None, fetched_at=NOW, verification_status="VERIFIED",
        costs=[CostDTO(amount=fare, currency_code=currency, cost_type="FARE", cost_basis="PER_PERSON",
                       amount_status="PROVIDED" if fare is not None else "UNKNOWN")], **overrides,
    )


def successful(options, provider="TAGO"):
    return ApiResultDTO(ok=True, provider=provider, fetched_at=NOW, data=options)


def failed(code, provider="TAGO"):
    return ApiResultDTO(ok=False, provider=provider, fetched_at=NOW, error=ErrorDTO(code=code, message="fixture"))


def transport_stub(responses, policies=None):
    transport = Mock()
    transport.transit_provider = "ODSAY"
    transport.search.side_effect = lambda key, query: responses[key]
    transport.routes.resolve.side_effect = lambda key: (None, (policies or {}).get(key, TAGO_POLICY))
    return transport


class RouteSearchTests(TripApiTestCase):
    def test_ranking_weights_zero_fare_deduplication_and_max_two_alternatives(self):
        query = scheduled_query(EXPRESS_BUS)
        quickest = route_option(query, "fast", seconds=100, fare=1000)
        free = route_option(query, "free", seconds=200, fare=0)
        slow = route_option(query, "slow", seconds=300, fare=500)
        far = route_option(query, "far", seconds=400, fare=1000)
        unknown = route_option(query, "unknown", fare=None)
        adapter = transport_stub({
            "TAGO_EXPRESS_BUS": successful([quickest, quickest, free, slow, far, unknown]),
            "TAGO_INTERCITY_BUS": failed("UNSUPPORTED_MODE"),
        })
        response = search_routes(query, transport=adapter).response()
        self.assertEqual(response["recommended"]["option_id"], "free")
        self.assertEqual(Decimal(response["recommended"]["score"]), Decimal("0.50") / 3)
        self.assertEqual(response["recommended"]["costs"][0]["amount"], "0")
        self.assertEqual(len(response["alternatives"]), 2)
        self.assertEqual(len(response["options"]), 5)
        self.assertEqual(response["unranked"][0]["option_id"], "unknown")
        self.assertIn("UNSUPPORTED_MODE", response["warnings"])

    def test_deadline_and_budget_use_group_amount_and_keep_unverified_separate(self):
        query = scheduled_query(EXPRESS_BUS).model_copy(update={
            "party_size": 2, "budget": Decimal("1000"), "budget_is_hard_limit": True,
        })
        query.arrival_deadline = query.departure_at + timedelta(seconds=180)
        options = [
            route_option(query, "within", fare=500),
            route_option(query, "over", fare=501),
            route_option(query, "late", seconds=200),
            route_option(query, "foreign", fare=1, currency="JPY"),
        ]
        result = search_routes(query, transport=transport_stub({
            "TAGO_EXPRESS_BUS": successful(options), "TAGO_INTERCITY_BUS": successful([]),
        })).response()
        self.assertEqual([item["option_id"] for item in result["options"]], ["within", "foreign"])
        self.assertEqual(result["alternatives"], [])
        self.assertIn("BUDGET_UNVERIFIED", result["unranked"][0]["reasons"])
        self.assertFalse(result["unranked"][0]["selection_allowed"])

    def test_policy_prevents_scoring_and_hides_geometry_and_source_references(self):
        query = route_query(allowed_modes=["TRANSIT", "WALK"])
        unsafe = route_option(query, "internal", provider="ODSAY", mode="TRANSIT", has_schedule=False,
                              external_ref="private", geometry=[query.origin.coordinate])
        result = search_routes(query, transport=transport_stub(
            {"TMAP": failed("UPSTREAM_TIMEOUT"), "ODSAY": successful([unsafe], "ODSAY")},
            {"ODSAY": ROAD_POLICIES["ODSAY"]},
        )).response()
        self.assertIsNone(result["recommended"])
        self.assertEqual(result["options"], result["unranked"])
        self.assertNotIn("geometry", result["options"][0])
        self.assertNotIn("external_ref", result["options"][0])
        self.assertEqual(result["provider_errors"][0]["code"], "UPSTREAM_TIMEOUT")

    def test_endpoint_requires_session_and_csrf_and_matches_frontend_contract(self):
        url = reverse("transport-search")
        body = route_query(allowed_modes=["CAR"]).model_dump(mode="json")
        browser = APIClient(enforce_csrf_checks=True)
        self.assertEqual(browser.post(url, body, format="json").status_code, 401)
        browser.force_login(self.user)
        self.assertEqual(browser.post(url, body, format="json").status_code, 403)
        token = browser.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
        with patch("transport.search.DomesticTransport", return_value=transport_stub({"KAKAO_MOBILITY": successful([])})):
            response = browser.post(url, body, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["options"], [])
        self.assertIn("no-store", response["Cache-Control"])
        with patch("transport.search.DomesticTransport", return_value=transport_stub(
            {"KAKAO_MOBILITY": failed("UPSTREAM_TIMEOUT")}
        )):
            response = self.client.post(url, body, format="json")
        self.assertEqual(response.status_code, 504)
        body["destination"] = body["origin"]
        self.assertEqual(self.client.post(url, body, format="json").status_code, 400)
