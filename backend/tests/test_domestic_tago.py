from datetime import datetime, timedelta
from io import BytesIO
from unittest.mock import Mock

from django.test import SimpleTestCase

from common.dto import ApiResultDTO, LocationDTO, RouteQueryDTO, TransportOptionDTO
from integrations.adapters.domestic.common import JsonClient
from integrations.adapters.domestic.tago import (
    DOMESTIC_FLIGHT, EXPRESS_BUS, INTERCITY_BUS, KST, TRAIN, StopQuery, TagoAdapter,
)


def envelope(row_or_rows, *, total=None):
    if total is None:
        total = len(row_or_rows) if isinstance(row_or_rows, list) else 1
    return {"response": {"header": {"resultCode": "00"},
                         "body": {"items": {"item": row_or_rows}, "totalCount": total}}}


def scheduled_query(service, *, day=None, hour=0):
    def loc(name, ref):
        return LocationDTO(name=name, location_type=service.location_type, external_id=ref, provider="TAGO")

    return RouteQueryDTO(origin=loc("출발", "A001"), destination=loc("도착", "B002"),
                         departure_at=datetime.combine(day or datetime(2027, 1, 5).date(),
                                                       datetime.min.time(), KST) + timedelta(hours=hour))


class DomesticTagoTests(SimpleTestCase):
    def setUp(self):
        self.stub = Mock()

    def test_lookup_supports_singleton_and_bounded_pagination(self):
        adapter = TagoAdapter("encoded%2Bkey", TRAIN, client=self.stub)
        self.stub.request.side_effect = [
            envelope({"nodeid": "A001", "nodename": "서울역"}, total=2),
            envelope({"nodeid": "B002", "nodename": "서대전역"}, total=2),
        ]
        result = adapter.lookup(StopQuery("서울", "11"))
        self.assertTrue(result.ok, result.error)
        self.assertEqual([location.external_id for location in result.data], ["A001"])
        calls = self.stub.request.call_args_list
        self.assertEqual([call.kwargs["params"]["pageNo"] for call in calls], [1, 2])
        self.assertEqual(calls[0].kwargs["params"]["serviceKey"], "encoded+key")
        self.assertEqual(calls[0].kwargs["params"]["cityCode"], "11")

    def test_rail_and_express_keep_zeros_skip_invalid_rows_and_preserve_route_reference(self):
        for service, extra, expected_type in (
            (TRAIN, {"adultcharge": 0, "trainNo": 317}, None),
            (EXPRESS_BUS, {"charge": "0", "routeId": "ROUTE-1", "gradeNm": "우등"}, "EXPRESS_BUS"),
        ):
            with self.subTest(service=service.resource):
                good = {"depPlandTime": 202701051350, "arrPlandTime": "202701051550", **extra}
                self.stub.request.return_value = envelope([good, {**good, "arrPlandTime": 202701052460}])
                result = TagoAdapter("synthetic", service, client=self.stub).fetch(scheduled_query(service, hour=13))
                self.assertTrue(result.ok, result.error)
                self.assertEqual(result.warnings, ["TAGO_INVALID_ROWS_SKIPPED"])
                option = ApiResultDTO[list[TransportOptionDTO]].model_validate_json(result.model_dump_json()).data[0]
                self.assertEqual(option.duration_sec, 7200)
                self.assertEqual(option.costs[0].amount, 0)
                self.assertEqual(option.schedule.departure_at.utcoffset(), timedelta(hours=9))
                self.assertEqual(option.schedule.route_ref, extra.get("routeId"))
                self.assertIsNone(option.schedule.service_ref)
                self.assertEqual(option.transport_service_type, expected_type)

    def test_large_intercity_reference_list_is_complete_without_changing_timetable_paging(self):
        locations = [{"terminalid": f"TEST_{index}", "terminalnm": f"테스트터미널{index}"} for index in range(2601)]
        self.stub.request.side_effect = [envelope(locations[:1000], total=2601),
                                         envelope(locations[1000:2000], total=2601),
                                         envelope(locations[2000:], total=2601)]
        result = TagoAdapter("synthetic", INTERCITY_BUS, client=self.stub).lookup(StopQuery())
        self.assertTrue(result.ok, result.error)
        self.assertEqual(len(result.data), 2601)
        self.assertEqual(result.warnings, [])
        calls = self.stub.request.call_args_list
        self.assertEqual([call.kwargs["params"]["pageNo"] for call in calls], [1, 2, 3])
        self.assertTrue(all(call.kwargs["params"]["numOfRows"] == 1000 for call in calls))
        self.stub.reset_mock()
        self.stub.request.side_effect = None
        self.stub.request.return_value = envelope([])
        result = TagoAdapter("synthetic", EXPRESS_BUS, client=self.stub).fetch(scheduled_query(EXPRESS_BUS))
        self.assertTrue(result.ok)
        self.assertEqual(self.stub.request.call_args.kwargs["params"]["numOfRows"], 100)

    def test_flight_zero_is_unknown_and_future_intercity_is_unsupported(self):
        self.stub.request.return_value = envelope({
            "depPlandTime": 202701051400, "arrPlandTime": 202701051520, "economyCharge": 0,
            "vihicleId": "TEST1", "airlineNm": "테스트 항공",
        })
        result = TagoAdapter("synthetic", DOMESTIC_FLIGHT, client=self.stub).fetch(scheduled_query(DOMESTIC_FLIGHT))
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.data[0].schedule.service_number, "TEST1")
        self.assertIsNone(result.data[0].costs[0].amount)
        self.assertEqual(result.data[0].costs[0].amount_status, "UNKNOWN")
        self.assertEqual(result.data[0].verification_status, "PARTIAL")
        self.stub.reset_mock()
        future = scheduled_query(INTERCITY_BUS, day=datetime.now(KST).date() + timedelta(days=1))
        result = TagoAdapter("synthetic", INTERCITY_BUS, client=self.stub).fetch(future)
        self.assertEqual(result.error.code, "UNSUPPORTED_MODE")
        self.stub.request.assert_not_called()

    def test_same_day_intercity_crosses_midnight_and_returns_unchecked_fare(self):
        self.stub.request.return_value = envelope({
            "depPlandTime": 202701052350, "arrPlandTime": 202701060010, "routeId": "ROUTE-1",
        })
        adapter = TagoAdapter("synthetic", INTERCITY_BUS, client=self.stub)
        options, warnings = adapter.fetch_data(scheduled_query(INTERCITY_BUS), datetime(2027, 1, 5, tzinfo=KST))
        self.assertEqual(warnings, [])
        self.assertEqual(options[0].schedule.route_ref, "ROUTE-1")
        self.assertIsNone(options[0].schedule.service_ref)
        self.assertIsNone(options[0].costs[0].amount)
        self.assertEqual(options[0].duration_sec, 1200)

    def test_provider_errors_normal_empty_bad_timetable_and_invalid_id(self):
        query = scheduled_query(TRAIN)
        adapter = TagoAdapter("synthetic", TRAIN, client=self.stub)
        self.stub.request.return_value = {"response": {"header": {"resultCode": "22", "resultMsg": "secret"}}}
        result = adapter.fetch(query)
        self.assertEqual(result.error.code, "RATE_LIMITED")
        self.assertNotIn("secret", result.model_dump_json())
        self.stub.request.return_value = {"response": {"header": {"resultCode": "00"},
                                                        "body": {"items": "", "totalCount": 0}}}
        result = adapter.fetch(query)
        self.assertTrue(result.ok)
        self.assertEqual(result.data, [])
        self.stub.request.return_value = envelope({"depPlandTime": 202701041400, "arrPlandTime": 202701041505})
        self.assertEqual(adapter.fetch(query).error.code, "INVALID_RESPONSE")
        self.stub.reset_mock()
        query.origin.external_id = "A&secret"
        self.assertEqual(adapter.fetch(query).error.code, "INVALID_REQUEST")
        self.stub.request.assert_not_called()

    def test_tago_xml_gateway_error_uses_only_the_safe_code(self):
        opener = Mock()
        opener.open.return_value = BytesIO(
            b"<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>30</returnReasonCode>"
            b"<returnAuthMsg>secret</returnAuthMsg></cmmMsgHeader></OpenAPI_ServiceResponse>",
        )
        result = TagoAdapter("synthetic", TRAIN, client=JsonClient(opener=opener)).fetch(scheduled_query(TRAIN))
        self.assertEqual(result.error.code, "AUTH_ERROR")
        self.assertEqual(result.error.upstream_code, "30")
        self.assertNotIn("secret", result.model_dump_json())
