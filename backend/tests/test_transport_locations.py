from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from common.dto import ApiResultDTO, ErrorDTO, LocationDTO
from integrations.adapters.domestic.kakao_local import LocalSearchQuery
from integrations.policies import ProviderPolicy
from transport.locations import public_locations, search_locations
from transport.search import eligible_providers


def response(data=None, code=None, warnings=None):
    return ApiResultDTO(ok=not code, provider="KAKAO_LOCAL", data=data,
                        error=ErrorDTO(code=code, message="private diagnostic") if code else None,
                        warnings=warnings or [], fetched_at=datetime.now(UTC))


def location():
    return LocationDTO(name="테스트역", address="서울 중구 테스트로 1", location_type="PLACE",
                       provider="KAKAO_LOCAL", external_id="private-place-ref",
                       country_code="KR", timezone="Asia/Seoul",
                       coordinate={"latitude": 37.5, "longitude": 127.0})


class AddressLookupTests(SimpleTestCase):
    def test_address_has_priority_and_keyword_fallback_only_for_successful_empty(self):
        service = Mock()
        service.search_locations.return_value = response([location()])
        self.assertTrue(search_locations("테스트로 1", transport=service).ok)
        service.search_locations.assert_called_once_with(LocalSearchQuery(text="테스트로 1", kind="address", size=8))
        service.reset_mock()
        service.search_locations.side_effect = [response([]), response([location()])]
        self.assertEqual(len(search_locations("테스트역", transport=service).data), 1)
        self.assertEqual([call.args[0].kind for call in service.search_locations.call_args_list], ["address", "keyword"])

    def test_provider_error_is_not_hidden_by_keyword_search(self):
        for code in ("AUTH_ERROR", "RATE_LIMITED", "UPSTREAM_TIMEOUT"):
            service = Mock()
            service.search_locations.return_value = response(code=code)
            self.assertEqual(search_locations("테스트역", transport=service).error.code, code)
            service.search_locations.assert_called_once()

    def test_projection_excludes_place_reference_and_obeys_policy(self):
        result = response([location()])
        self.assertEqual(set(public_locations(result)[0]), {"name", "address", "coordinate", "provider"})
        with patch("transport.locations.KAKAO_LOCAL_POLICY", ProviderPolicy()):
            self.assertEqual(public_locations(result), [])


class AddressSearchApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="address-reader", nickname="주소 검색")

    def setUp(self):
        cache.clear()
        self.url = reverse("transport-location-search")
        self.client.force_login(self.user)

    def test_authentication_csrf_and_validation_precede_external_lookup(self):
        with patch("transport.views.search_locations") as lookup:
            for query in ("", " ", "가", "가" * 201):
                self.assertEqual(self.client.post(self.url, {"query": query}, format="json").status_code, 400)
            anonymous = APIClient()
            self.assertEqual(anonymous.post(self.url, {"query": "테스트역"}, format="json").status_code, 401)
            csrf = APIClient(enforce_csrf_checks=True)
            csrf.force_login(self.user)
            self.assertEqual(csrf.post(self.url, {"query": "테스트역"}, format="json").status_code, 403)
            lookup.assert_not_called()

    def test_only_approved_fields_and_no_store_even_on_errors(self):
        with patch("transport.views.search_locations", return_value=response([location()], warnings=["KAKAO_LOCAL_MORE_RESULTS"])) as lookup:
            res = self.client.post(self.url, {"query": "  테스트역  "}, format="json")
        self.assertEqual(res.status_code, 200)
        lookup.assert_called_once_with("테스트역")
        self.assertTrue(res.data["has_more"])
        self.assertEqual(res.data["results"][0]["coordinate"], {"latitude": 37.5, "longitude": 127.0})
        self.assertNotIn("private-place-ref", str(res.data))
        self.assertIn("no-store", res["Cache-Control"])
        for code, status in (("AUTH_ERROR", 503), ("RATE_LIMITED", 429), ("UPSTREAM_TIMEOUT", 504), ("INVALID_RESPONSE", 502)):
            with patch("transport.views.search_locations", return_value=response(code=code)):
                res = self.client.post(self.url, {"query": "테스트역"}, format="json")
            self.assertEqual(res.status_code, status)
            self.assertNotIn("private diagnostic", str(res.data))
            self.assertIn("no-store", res["Cache-Control"])

    def test_empty_results_are_successful_and_requests_are_throttled(self):
        with patch("transport.views.search_locations", return_value=response([])) as lookup:
            for _ in range(30):
                res = self.client.post(self.url, {"query": "없는 주소"}, format="json")
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.data["count"], 0)
            self.assertEqual(self.client.post(self.url, {"query": "없는 주소"}, format="json").status_code, 429)
            self.assertEqual(lookup.call_count, 30)

    def test_selected_address_uses_existing_route_pipeline(self):
        origin = location().model_dump(mode="json", exclude={"external_id"})
        destination = {**origin, "name": "도착 건물", "address": "서울 중구 테스트로 2",
                       "coordinate": {"latitude": 37.51, "longitude": 127.01}}
        result = SimpleNamespace(all_failed=False, response=lambda: {"options": [], "warnings": []})
        with patch("transport.views.search_routes", return_value=result) as search:
            res = self.client.post(reverse("transport-search"), {"origin": origin, "destination": destination,
                                   "allowed_modes": ["CAR", "WALK", "TRANSIT"]}, format="json")
        self.assertEqual(res.status_code, 200)
        query = search.call_args.args[0]
        self.assertEqual(query.origin.address, "서울 중구 테스트로 1")
        self.assertEqual(query.destination.coordinate.latitude, 37.51)
        self.assertEqual(eligible_providers(query), ["KAKAO_MOBILITY", "TMAP", "KAKAO_TRANSIT"])
