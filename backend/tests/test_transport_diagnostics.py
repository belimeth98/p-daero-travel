from unittest.mock import Mock, patch
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.urls import reverse

from integrations.adapters.domestic.road import OdsayTransitAdapter
from transport.domestic import DomesticTransport
from transport.search import search_routes

from .test_domestic_road import route_query
from .test_trips import TripApiTestCase


class TransportDiagnosticsTests(SimpleTestCase):
    def test_odsay_auth_failure_is_not_a_retryable_generic_500(self):
        client = Mock()
        for field in ("msg", "message"):
            client.request.return_value = {"error": [{"code": "500", field: "[ApiKeyAuthFailed] never echo this"}]}
            result = OdsayTransitAdapter("synthetic", client=client).fetch(route_query(allowed_modes=["TRANSIT"]))
            self.assertEqual(result.error.code, "AUTH_ERROR")
            self.assertFalse(result.error.retryable)
            self.assertNotIn("never echo", result.model_dump_json())
        client.request.return_value = {"error": {"code": "500", "message": "unrelated provider fault"}}
        result = OdsayTransitAdapter("synthetic", client=client).fetch(route_query(allowed_modes=["TRANSIT"]))
        self.assertEqual(result.error.code, "UPSTREAM_ERROR")
        self.assertTrue(result.error.retryable)

    def test_long_route_budget_and_transit_failure_explain_why_only_walking_remains(self):
        def payload(url, **kwargs):
            if "kakaomobility" in url:
                return {"routes": [{"result_code": 0, "summary": {
                    "distance": 150000, "duration": 7200, "fare": {"taxi": 150000, "toll": 7000},
                }}]}
            if "tmap" in url:
                return {"features": [{"properties": {"totalDistance": 140000, "totalTime": 105000}}]}
            return {"error": {"code": "500", "message": "[ApiKeyAuthFailed] diagnostic"}}
        client = Mock()
        client.request.side_effect = payload
        service = DomesticTransport(env={"KAKAO_REST_API_KEY": "synthetic", "TMAP_APP_KEY": "synthetic",
                                         "ODSAY_API_KEY": "synthetic", "DOMESTIC_TRANSIT_PROVIDER": "ODSAY"}, client=client)
        query = route_query(allowed_modes=["TAXI", "WALK", "TRANSIT"], party_size=2,
                            budget="50000", budget_is_hard_limit=True)
        result = search_routes(query, transport=service).response()
        self.assertEqual([option["mode"] for option in result["options"]], ["WALK"])
        self.assertEqual(result["excluded"], [{"mode": "TAXI", "reason": "BUDGET_EXCEEDED"}])
        self.assertIn("BUDGET_LIMIT_EXCLUDED", result["warnings"])
        self.assertEqual(result["provider_errors"], [{"provider": "ODSAY", "code": "AUTH_ERROR", "retryable": False}])
        self.assertEqual(set(result["excluded"][0]), {"mode", "reason"})
        query.budget_is_hard_limit = False
        result = search_routes(query, transport=service).response()
        self.assertEqual({option["mode"] for option in result["options"]}, {"TAXI", "WALK"})
        self.assertEqual(result["excluded"], [])


class TransportAuthApiTests(TripApiTestCase):
    def test_only_transit_auth_failure_has_a_safe_actionable_message(self):
        result = SimpleNamespace(all_failed=True, provider_errors=[{"code": "AUTH_ERROR"}])
        with patch("transport.views.search_routes", return_value=result):
            response = self.client.post(reverse("transport-search"),
                                        route_query(allowed_modes=["TRANSIT"]).model_dump(mode="json"), format="json")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["error"]["code"], "TRANSPORT_AUTH_ERROR")
        self.assertIn("인증", response.data["error"]["message"])
        self.assertIn("no-store", response["Cache-Control"])
