from unittest.mock import Mock

from django.test import SimpleTestCase

from integrations.adapters.domestic.road import KakaoTaxiAdapter, ROAD_POLICIES
from integrations.policies import DataUse
from transport.domestic import DomesticTransport
from transport.search import search_routes

from .test_domestic_road import route_query


def payload(taxi=8000, toll=1500):
    return {"routes": [{"result_code": 0, "summary": {
        "distance": 5000, "duration": 900, "fare": {"taxi": taxi, "toll": toll},
    }}]}


class TaxiTransportTests(SimpleTestCase):
    def test_uses_provider_taxi_estimate_per_car_without_fuel_or_toll_addition(self):
        client = Mock()
        client.request.return_value = payload()
        service = DomesticTransport(env={"KAKAO_REST_API_KEY": "synthetic"}, client=client)
        service.fuel_prices.fetch = Mock(side_effect=AssertionError("Taxi must not fetch fuel prices"))
        query = route_query(allowed_modes=["TAXI"], party_size=3)
        result = service.search("KAKAO_TAXI", query)
        self.assertTrue(result.ok, result.error)
        option = result.data[0]
        self.assertEqual((option.mode, option.requested_mode), ("TAXI", "TAXI"))
        self.assertEqual((option.costs[0].amount, option.costs[0].cost_type, option.costs[0].cost_basis),
                         (8000, "FARE", "GROUP"))
        self.assertEqual(option.costs[0].price_kind, "ESTIMATE")
        self.assertIsNone(option.fuel_estimate)
        self.assertIsNone(option.total_cost)
        service.fuel_prices.fetch.assert_not_called()
        client.request.assert_called_once()
        self.assertEqual(client.request.call_args.args[0], KakaoTaxiAdapter.url)
        self.assertNotIn("fuel", str(client.request.call_args.kwargs["params"]))

    def test_missing_fare_is_unknown_zero_is_preserved_and_negative_is_invalid(self):
        client = Mock()
        adapter = KakaoTaxiAdapter("synthetic", client=client)
        query = route_query(allowed_modes=["TAXI"])
        for value, expected in ((None, None), (0, 0)):
            client.request.return_value = payload(taxi=value)
            result = adapter.fetch(query)
            self.assertTrue(result.ok)
            self.assertEqual(result.data[0].costs[0].amount, expected)
            if value is None:
                self.assertEqual(result.data[0].verification_status, "PARTIAL")
                self.assertEqual(result.data[0].costs[0].amount_status, "UNKNOWN")
        client.request.return_value = payload(taxi=-1)
        self.assertEqual(adapter.fetch(query).error.code, "INVALID_RESPONSE")

    def test_taxi_route_projection_budget_and_policy(self):
        client = Mock()
        client.request.return_value = payload()
        service = DomesticTransport(env={"KAKAO_REST_API_KEY": "synthetic"}, client=client)
        service.fuel_prices.fetch = Mock(side_effect=AssertionError("Unexpected fuel lookup"))
        query = route_query(allowed_modes=["TAXI"], party_size=3, budget="8000", budget_is_hard_limit=True)
        result = search_routes(query, transport=service).response()
        self.assertEqual(len(result["options"]), 1)
        self.assertEqual(result["options"][0]["mode"], "TAXI")
        self.assertEqual(result["options"][0]["costs"][0]["amount"], "8000")
        self.assertNotIn("fuel_estimate", result["options"][0])
        self.assertNotIn("total_cost", result["options"][0])
        query = route_query(allowed_modes=["TAXI"], budget="7999", budget_is_hard_limit=True)
        self.assertEqual(search_routes(query, transport=service).response()["options"], [])
        for use in (DataUse.PERSIST, DataUse.CACHE, DataUse.AI_EXPORT):
            self.assertFalse(ROAD_POLICIES["KAKAO_TAXI"].allows("costs", use, ttl_seconds=60))
