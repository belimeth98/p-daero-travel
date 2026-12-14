from decimal import Decimal
from unittest.mock import Mock

from django.test import SimpleTestCase

from common.dto import ApiResultDTO, FuelPriceDTO, TransportOptionDTO
from common.enums import FuelType
from integrations.adapters.domestic.opinet import OPINET_POLICY, PRODUCT_CODES, OpinetFuelPriceAdapter
from integrations.adapters.domestic.tago import TRAIN, StopQuery
from integrations.policies import DataUse
from transport.domestic import DomesticTransport

from .test_domestic_road import route_query
from .test_domestic_tago import envelope, scheduled_query


def road_data(*, toll=0, distance=1250):
    return {"routes": [{"result_code": 0, "summary": {
        "distance": distance, "duration": 180, "fare": {"toll": toll, "taxi": 10000},
    }}]}


class OpinetTests(SimpleTestCase):
    def setUp(self):
        self.stub = Mock()

    def test_maps_all_supported_products_and_serializes_dto(self):
        self.stub.request.return_value = {"RESULT": {"OIL": [
            {"PRODCD": code, "PRICE": "1800.35", "TRADE_DT": "20270105"} for code in PRODUCT_CODES.values()
        ]}}
        adapter = OpinetFuelPriceAdapter("synthetic", client=self.stub)
        for fuel_type in FuelType:
            with self.subTest(fuel_type=fuel_type):
                result = adapter.fetch(fuel_type)
                self.assertTrue(result.ok, result.error)
                data = ApiResultDTO[FuelPriceDTO].model_validate_json(result.model_dump_json()).data
                self.assertEqual(data.fuel_type, fuel_type)
                self.assertEqual(data.unit_price, Decimal("1800.35"))
                self.assertEqual(data.currency_code, "KRW")

    def test_empty_invalid_and_missing_key_are_distinguished(self):
        adapter = OpinetFuelPriceAdapter("synthetic", client=self.stub)
        self.stub.request.return_value = {"RESULT": {"OIL": []}}
        self.assertEqual(adapter.fetch(FuelType.GASOLINE).error.code, "AMBIGUOUS_EMPTY")
        self.stub.request.return_value = {"RESULT": {"OIL": [{"PRODCD": "B027", "PRICE": 0}]}}
        self.assertEqual(adapter.fetch(FuelType.GASOLINE).error.code, "INVALID_RESPONSE")
        self.stub.reset_mock()
        self.assertEqual(OpinetFuelPriceAdapter("", client=self.stub).fetch(FuelType.GASOLINE).error.code,
                         "AUTH_ERROR")
        self.stub.request.assert_not_called()

    def test_opinet_policy_only_allows_current_calculation_and_permitted_display(self):
        self.assertTrue(OPINET_POLICY.allows("unit_price", DataUse.CALCULATE))
        for use in (DataUse.PERSIST, DataUse.CACHE, DataUse.AI_EXPORT):
            self.assertFalse(OPINET_POLICY.allows("unit_price", use, ttl_seconds=60))


class DomesticTransportTests(SimpleTestCase):
    def setUp(self):
        self.stub = Mock()
        self.service = DomesticTransport(env={"KAKAO_REST_API_KEY": "synthetic", "OPINET_API_KEY": "synthetic",
                                             "DATA_GO_KR_KEY": "synthetic"}, client=self.stub)

    def test_car_computes_group_cost_using_opinet_and_keeps_zero_toll(self):
        self.stub.request.side_effect = [
            road_data(),
            {"RESULT": {"OIL": [{"PRODCD": "B027", "PRICE": "1800", "TRADE_DT": "20270105"}]}},
        ]
        result = self.service.search("KAKAO_MOBILITY", route_query(party_size=4))
        self.assertTrue(result.ok, result.error)
        option = ApiResultDTO[list[TransportOptionDTO]].model_validate_json(result.model_dump_json()).data[0]
        self.assertEqual(option.costs[0].amount, 0)
        self.assertEqual(option.total_cost.amount, Decimal("187.50"))
        self.assertEqual(option.total_cost.cost_basis, "GROUP")
        self.assertEqual(option.fuel_estimate.fuel_price.provider, "OPINET")
        self.assertEqual(option.fuel_estimate.efficiency_km_per_l, Decimal("12"))
        self.assertEqual(self.stub.request.call_count, 2)

    def test_manual_price_bypasses_opinet_and_preserves_per_vehicle_amount(self):
        self.stub.request.return_value = road_data(toll=1100, distance=4500)
        manual = FuelPriceDTO(provider="MANUAL", fuel_type=FuelType.DIESEL, unit_price=1700, currency_code="KRW")
        query = route_query(fuel_type=FuelType.DIESEL, manual_fuel_price=manual, efficiency_km_per_l=10)
        result = self.service.search("KAKAO_MOBILITY", query)
        self.assertTrue(result.ok, result.error)
        option = result.data[0]
        self.assertEqual(option.fuel_estimate.estimated_fuel_cost.amount, Decimal("765.00"))
        self.assertEqual(option.total_cost.amount, Decimal("1865.00"))
        self.stub.request.assert_called_once()

    def test_zero_distance_manual_currency_mismatch_and_rounding(self):
        manual = FuelPriceDTO(provider="MANUAL", fuel_type=FuelType.GASOLINE, unit_price="1010", currency_code="KRW")
        self.stub.request.return_value = road_data(distance=5)
        result = self.service.search("KAKAO_MOBILITY", route_query(manual_fuel_price=manual))
        self.assertEqual(result.data[0].total_cost.amount, Decimal("0.42"))
        self.stub.request.return_value = road_data(distance=0)
        result = self.service.search("KAKAO_MOBILITY", route_query(manual_fuel_price=manual))
        self.assertEqual(result.data[0].total_cost.amount, 0)
        manual.currency_code = "USD"
        result = self.service.search("KAKAO_MOBILITY", route_query(manual_fuel_price=manual))
        self.assertIsNone(result.data[0].total_cost.amount)
        self.assertIn("CAR_TOTAL_UNAVAILABLE", result.warnings)

    def test_missing_price_or_toll_keeps_known_component_and_unknown_total(self):
        self.stub.request.side_effect = [road_data(toll=1300), {"RESULT": {"OIL": []}}]
        result = self.service.search("KAKAO_MOBILITY", route_query())
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.data[0].costs[0].amount, 1300)
        self.assertIsNone(result.data[0].total_cost.amount)
        self.assertIn("FUEL_PRICE_UNAVAILABLE", result.warnings)
        self.stub.request.side_effect = [
            road_data(toll=None), {"RESULT": {"OIL": [{"PRODCD": "B027", "PRICE": "1800"}]}},
        ]
        result = self.service.search("KAKAO_MOBILITY", route_query())
        self.assertIsNotNone(result.data[0].fuel_estimate.estimated_fuel_cost.amount)
        self.assertIsNone(result.data[0].total_cost.amount)
        self.assertIn("OPINET_PRICE_DATE_UNAVAILABLE", result.warnings)

    def test_tago_uses_configured_service_lookup_and_timetable_and_unknown_modes_fail(self):
        self.stub.request.side_effect = [
            envelope({"nodeid": "A001", "nodename": "서울역"}),
            envelope({"depPlandTime": 202701051350, "arrPlandTime": 202701051550, "adultcharge": "6000"}),
        ]
        locations = self.service.lookup("TAGO_TRAIN", StopQuery("서울", "11"))
        self.assertTrue(locations.ok, locations.error)
        routes = self.service.search("TAGO_TRAIN", scheduled_query(TRAIN))
        self.assertTrue(routes.ok, routes.error)
        self.assertEqual(routes.data[0].costs[0].amount, 6000)
        self.assertEqual(self.service.search("UNKNOWN", route_query()).error.code, "UNSUPPORTED_MODE")
        self.assertEqual(self.service.lookup("TMAP", StopQuery()).error.code, "UNSUPPORTED_MODE")
        self.assertEqual(self.stub.request.call_count, 2)
