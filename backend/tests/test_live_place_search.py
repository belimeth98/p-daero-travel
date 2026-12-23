import json
from unittest.mock import patch

from django.db.models import F
from django.urls import reverse

from assistant.models import AIProposal, TripGuide
from common.enums import ErrorCode
from destinations.models import Destination
from integrations.adapters.domestic.common import AdapterFailure
from integrations.adapters.domestic.kakao_local import KAKAO_LOCAL_POLICY
from integrations.adapters.overseas.places import PLACE_POLICY
from integrations.policies import DataUse
from trips.models import Itinerary, Trip

from .test_trips import TripApiTestCase


class LivePlaceSearchTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip(city_ids=[self.seoul.pk, self.tokyo.pk])
        self.tid = self.trip["id"]
        self.url = reverse("trip-guide-place-search", args=[self.tid])
        self.guide = TripGuide.objects.create(trip_id=self.tid, step=1, revision=1)
        env = patch.dict("os.environ", {"KAKAO_REST_API_KEY": "synthetic-kakao", "GOOGLE_MAPS_SERVER_KEY": "synthetic-google"})
        env.start()
        self.addCleanup(env.stop)
        http = patch("integrations.adapters.domestic.common.JsonClient.request")
        self.http = http.start()
        self.addCleanup(http.stop)
        self.http.return_value = self.kakao()

    def kakao(self):
        return {"meta": {"is_end": True}, "documents": [{"id": "1234", "place_name": "합성 외부 장소",
                 "address_name": "서울 합성로 1", "x": "126.98", "y": "37.56", "phone": "excluded"}]}

    def google(self, **changes):
        row = {"id": "synthetic-google-id", "displayName": {"text": "합성 해외 장소"},
               "formattedAddress": "도쿄 합성로 2", "addressComponents": [{"types": ["country"], "shortText": "JP"}],
               "attributions": [{"provider": "합성 데이터 출처", "providerUri": "https://example.com/credit"}],
               "location": {"latitude": 35.68, "longitude": 139.76}, "photos": ["excluded"], **changes}
        return {"places": [row]}

    def search(self, **changes):
        return self.client.post(self.url, {"expected_revision": 1, "query": "외부 장소", **changes}, format="json")

    def test_domestic_db_miss_calls_existing_kakao_adapter_and_displays_only_allowed_fields(self):
        result = self.search()
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["source"], "KAKAO_LOCAL")
        self.assertIn("fetched_at", result.data)
        self.assertIn("no-store", result["Cache-Control"])
        row = result.data["results"][0]
        self.assertEqual(row["name"], "합성 외부 장소")
        self.assertFalse(row["selectable"])
        self.assertTrue(row["map_url"].startswith("https://map.kakao.com/link/search/"))
        for key in ("id", "external_id", "coordinate", "latitude", "phone", "raw"):
            self.assertNotIn(key, row)
        self.assertEqual(self.http.call_args.args[0], "https://dapi.kakao.com/v2/local/search/keyword.json")
        self.assertEqual(self.http.call_args.kwargs["params"]["query"], "서울 외부 장소")

    def test_foreign_city_calls_google_new_api_and_keeps_required_attributions(self):
        self.http.return_value = self.google()
        result = self.search(city_id=self.tokyo.pk)
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["source"], "GOOGLE_PLACES")
        self.assertEqual(result.data["attribution"], "Google Maps")
        row = result.data["results"][0]
        self.assertEqual(row["attributions"][0]["provider"], "합성 데이터 출처")
        self.assertIn("query_place_id=synthetic-google-id", row["map_url"])
        self.assertNotIn("external_id", row)
        self.assertNotIn("coordinate", row)
        self.assertTrue(row["selectable"])
        self.assertEqual(row["google_place_id"], "synthetic-google-id")
        self.assertEqual(self.http.call_args.args[0], "https://places.googleapis.com/v1/places:searchText")
        self.assertEqual(self.http.call_args.kwargs["body"]["regionCode"], "JP")
        self.assertIn("places.attributions", self.http.call_args.kwargs["headers"]["X-Goog-FieldMask"])

    def test_db_hit_never_calls_external_provider_or_llm(self):
        place = Destination.objects.create(city=self.seoul, provider="TOURAPI", external_id="synthetic-db", name="외부 장소")
        with patch("assistant.guide.request_reply") as llm:
            result = self.search()
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["source"], "DB")
        self.assertEqual(result.data["results"][0]["id"], place.pk)
        self.http.assert_not_called()
        llm.assert_not_called()

    def test_db_lookup_is_scoped_to_selected_trip_city(self):
        Destination.objects.create(city=self.tokyo, provider="WIKIDATA", external_id="Q98765", name="외部 장소")
        self.assertEqual(self.search(query="외部 장소").data["source"], "KAKAO_LOCAL")
        self.http.reset_mock()
        result = self.search(query="외部 장소", city_id=self.tokyo.pk)
        self.assertEqual(result.data["source"], "DB")
        self.http.assert_not_called()

    def test_provider_results_do_not_persist_or_reach_llm(self):
        with patch("assistant.guide.request_reply") as guide_llm, patch("assistant.proposals.request_reply") as proposal_llm:
            self.search()
            self.http.return_value = self.google()
            self.search(city_id=self.tokyo.pk)
        self.guide.refresh_from_db()
        self.assertEqual(self.guide.answers, {})
        self.assertEqual(self.guide.revision, 1)
        self.assertFalse(Destination.objects.exists())
        self.assertFalse(Itinerary.objects.exists())
        self.assertFalse(AIProposal.objects.exists())
        self.assertEqual(Trip.objects.get(pk=self.tid).plan_version, 1)
        guide_llm.assert_not_called()
        proposal_llm.assert_not_called()

    def test_missing_keys_fail_with_safe_configuration_hint_without_network(self):
        with patch.dict("os.environ", {"KAKAO_REST_API_KEY": "", "GOOGLE_MAPS_SERVER_KEY": ""}):
            for city, key in ((self.seoul, "KAKAO_REST_API_KEY"), (self.tokyo, "GOOGLE_MAPS_SERVER_KEY")):
                result = self.search(city_id=city.pk)
                self.assertEqual(result.status_code, 503)
                self.assertEqual(result.data["error"]["setting"], key)
                self.assertEqual(result.data["error"]["code"], "AUTH_ERROR")
        self.http.assert_not_called()

    def test_provider_errors_are_distinct_and_never_return_raw_details(self):
        for code, status in ((ErrorCode.AUTH_ERROR, 503), (ErrorCode.RATE_LIMITED, 429),
                             (ErrorCode.UPSTREAM_TIMEOUT, 504), (ErrorCode.INVALID_RESPONSE, 502),
                             (ErrorCode.UPSTREAM_ERROR, 502)):
            with self.subTest(code=code):
                self.http.side_effect = AdapterFailure(code, message="excluded raw provider text")
                result = self.search()
                self.assertEqual(result.status_code, status)
                self.assertNotIn("excluded", json.dumps(result.data))
                self.assertEqual(result.data["results"], [])
                self.assertIn("request_id", result.data)
                self.assertIn("retryable", result.data["error"])
                self.assertIn("fields", result.data["error"])

    def test_valid_empty_response_is_not_a_provider_error_or_model_fallback(self):
        for city, payload in ((self.seoul, {"documents": []}), (self.tokyo, {})):
            self.http.return_value = payload
            result = self.search(city_id=city.pk)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.data["results"], [])
            self.assertNotIn("error", result.data)

    def test_invalid_city_query_unknown_field_and_unrelated_step_do_not_call_provider(self):
        for changes in ({"city_id": 99999}, {"query": "X"}, {"query": "X" * 121}, {"raw": "forged"}):
            self.assertEqual(self.search(**changes).status_code, 400)
        self.guide.step = 2
        self.guide.save()
        self.assertEqual(self.search().status_code, 400)
        self.http.assert_not_called()

    def test_late_result_is_rejected_if_guide_or_trip_changes(self):
        for model, field in ((TripGuide, "revision"), (Trip, "plan_version")):
            def changed(*args, **kwargs):
                model.objects.filter(pk=self.guide.pk if model is TripGuide else self.tid).update(**{field: F(field) + 1})
                return self.kakao()
            self.http.side_effect = changed
            self.assertEqual(self.search().status_code, 409)
            TripGuide.objects.filter(pk=self.guide.pk).update(revision=1)

    def test_wrong_country_google_result_is_not_shown_as_local(self):
        self.http.return_value = self.google(addressComponents=[{"types": ["country"], "shortText": "US"}])
        result = self.search(city_id=self.tokyo.pk)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["results"], [])

    def test_malformed_provider_responses_are_rejected(self):
        for city, response in ((self.seoul, {"documents": [{}]}), (self.tokyo, {"places": [{}]}),
                               (self.tokyo, self.google(attributions="invalid"))):
            self.http.return_value = response
            self.assertEqual(self.search(city_id=city.pk).status_code, 502)

    def test_unsafe_attribution_link_is_removed_and_provider_credit_remains(self):
        self.http.return_value = self.google(attributions=[{"provider": "출처 이름", "providerUri": "javascript:alert(1)"}])
        result = self.search(city_id=self.tokyo.pk)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["results"][0]["attributions"], [{"provider": "출처 이름", "provider_uri": None}])

    def test_policy_enables_only_display_and_preserves_storage_and_export_blocks(self):
        for policy in (PLACE_POLICY, KAKAO_LOCAL_POLICY):
            self.assertTrue(policy.allows("name", DataUse.DISPLAY))
            # 카카오는 장소 ID와 장소 URL만 보관할 수 있다.
            for field in ("name", "address", "coordinate", "attributions",
                          *(["map_url"] if policy is PLACE_POLICY else [])):
                for use in (DataUse.PERSIST, DataUse.CACHE, DataUse.AI_EXPORT):
                    self.assertFalse(policy.allows(field, use, ttl_seconds=30))
        self.assertTrue(PLACE_POLICY.allows("external_id", DataUse.PERSIST))
        self.assertTrue(KAKAO_LOCAL_POLICY.allows("external_id", DataUse.PERSIST))

    def test_unsupported_foreign_country_returns_explicit_error_without_network(self):
        from destinations.models import City, Country
        france = Country.objects.create(code="FR", name_ko="프랑스", default_currency=self.krw)
        paris = City.objects.create(country=france, city_key="synthetic-paris", name_ko="파리", timezone="Europe/Paris")
        Trip.objects.get(pk=self.tid).cities.create(city=paris, visit_order=3)
        result = self.search(city_id=paris.pk)
        self.assertEqual(result.status_code, 400)
        self.assertEqual(result.data["error"]["code"], "PLACE_SEARCH_UNSUPPORTED")
        self.http.assert_not_called()

    def test_combined_city_and_query_length_is_validated_before_network(self):
        self.seoul.name_ko = "합성" * 50
        self.seoul.save(update_fields=["name_ko"])
        result = self.search(query="X" * 120)
        self.assertEqual(result.status_code, 400)
        self.http.assert_not_called()
