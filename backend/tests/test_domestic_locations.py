from unittest.mock import Mock

from django.test import SimpleTestCase

from common.dto import ApiResultDTO, LocationDTO
from integrations.adapters.domestic.kakao_local import KAKAO_LOCAL_POLICY, LocalSearchQuery
from integrations.policies import DataUse
from transport.domestic import DomesticTransport


class KakaoLocalTests(SimpleTestCase):
    def setUp(self):
        self.stub = Mock()
        self.service = DomesticTransport(env={"KAKAO_REST_API_KEY": "synthetic"}, client=self.stub)

    def test_keyword_keeps_same_name_places_distinct_and_uses_xy_order(self):
        self.stub.request.return_value = {"meta": {"is_end": False}, "documents": [
            {"id": "100", "place_name": "동명역", "address_name": "서울", "x": "126.97", "y": "37.55"},
            {"id": "200", "place_name": "동명역", "address_name": "대전", "x": "127.45", "y": "36.33"},
        ]}
        result = self.service.search_locations(LocalSearchQuery("동명역"))
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.warnings, ["KAKAO_LOCAL_MORE_RESULTS"])
        places = ApiResultDTO[list[LocationDTO]].model_validate_json(result.model_dump_json()).data
        self.assertEqual([place.external_id for place in places], ["100", "200"])
        self.assertEqual((places[0].coordinate.longitude, places[0].coordinate.latitude), (126.97, 37.55))
        self.assertEqual(places[0].location_type, "PLACE")
        self.assertTrue(self.stub.request.call_args.args[0].endswith("keyword.json"))

    def test_address_search_returns_coordinates_without_external_id(self):
        self.stub.request.return_value = {"documents": [
            {"address_name": "테스트로 1", "x": "127.4", "y": "36.3", "address": {"unused": "secret"}},
        ]}
        result = self.service.search_locations(LocalSearchQuery("테스트로 1", kind="address"))
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.data[0].location_type, "ADDRESS")
        self.assertIsNone(result.data[0].external_id)
        self.assertNotIn("secret", result.model_dump_json())
        self.assertTrue(self.stub.request.call_args.args[0].endswith("address.json"))

    def test_empty_bad_inputs_and_coordinates(self):
        self.stub.request.return_value = {"documents": []}
        result = self.service.search_locations(LocalSearchQuery("없는 곳"))
        self.assertTrue(result.ok)
        self.assertEqual(result.data, [])
        self.stub.request.return_value = {"documents": [{"id": "100", "place_name": "잘못된 좌표",
                                                        "address_name": "", "x": "36", "y": "127"}]}
        self.assertEqual(self.service.search_locations(LocalSearchQuery("좌표")).error.code, "INVALID_RESPONSE")
        self.stub.reset_mock()
        for query in (LocalSearchQuery("  "), LocalSearchQuery("테스트", size=16), LocalSearchQuery("테스트", page=0)):
            self.assertEqual(self.service.search_locations(query).error.code, "INVALID_REQUEST")
        self.stub.request.assert_not_called()

    def test_kakao_location_data_is_ephemeral(self):
        self.assertTrue(KAKAO_LOCAL_POLICY.allows("coordinate", DataUse.CALCULATE))
        for use in (DataUse.PERSIST, DataUse.CACHE, DataUse.AI_EXPORT):
            self.assertFalse(KAKAO_LOCAL_POLICY.allows("coordinate", use, ttl_seconds=60))
