from decimal import Decimal
from unittest.mock import Mock

from django.test import SimpleTestCase

from common.dto import ApiResultDTO, FuelPriceDTO
from common.enums import FuelType
from integrations.adapters.domestic.opinet import OPINET_POLICY, PRODUCT_CODES, OpinetFuelPriceAdapter
from integrations.adapters.domestic.tago import TRAIN, StopQuery
from integrations.policies import DataUse
from transport.domestic import DomesticTransport

from .test_domestic_road import route_query
from .test_domestic_tago import envelope, scheduled_query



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
