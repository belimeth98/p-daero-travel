import json
import os
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.db.migrations.loader import MigrationLoader
from django.db.models.deletion import ProtectedError
from django.test import TestCase, SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from destinations.models import City, Destination, Favorite
from destinations.tourapi import CollectionError, fetch_page, normalize_place


class DestinationApiTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="b-test", nickname="B")
        cls.other = get_user_model().objects.create_user(username="other-test", nickname="다른 회원")
        cls.city = City.objects.create(country_id="KR", city_key="synthetic", name_ko="합성도시", timezone="Asia/Seoul")
        cls.jp = City.objects.create(country_id="JP", city_key="synthetic", name_ko="합성일본", timezone="Asia/Tokyo")
        cls.place = Destination.objects.create(provider="TOURAPI", external_id="123", city=cls.city,
            name="합성 박물관", category_code="CULTURE", address="합성 주소", latitude="37.1", longitude="127.1")
        cls.recommend = Destination.objects.create(provider="TOURAPI", external_id="124", city=cls.city,
            name="합성 전시관", category_code="CULTURE", address="합성 주소2")
        cls.nature = Destination.objects.create(provider="TOURAPI", external_id="125", city=cls.city,
            name="가나다 합성 관광지", category_code="ATTRACTION")

    def test_search_filters_pagination_and_safe_projection(self):
        response = self.client.get("/api/v1/destinations/", {"country_code": "KR", "city_id": self.city.pk,
            "category": "CULTURE", "search": "박물관", "page_size": 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        result = response.data["results"][0]
        self.assertEqual(result["latitude"], "37.100000")
        self.assertEqual(result["attribution"], "한국관광공사 TourAPI")
        self.assertNotIn("name_local", result)

    def test_city_search_includes_places_without_address(self):
        self.client.force_login(self.user)
        for path in ("destinations/", "destinations/recommendations/"):
            response = self.client.get("/api/v1/" + path, {"country_code": "KR", "search": "합성도시"})
            self.assertEqual({item["id"] for item in response.data["results"]},
                             {self.place.pk, self.recommend.pk, self.nature.pk})

    def test_disabled_expired_and_unapproved_places_are_hidden(self):
        Destination.objects.create(provider="GOOGLE", external_id="secret", name="제한 필드")
        self.place.expires_at = timezone.now() - timedelta(seconds=1)
        self.place.save()
        self.recommend.is_active = False
        self.recommend.save()
        response = self.client.get("/api/v1/destinations/")
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(self.client.get(f"/api/v1/destinations/{self.place.pk}/").status_code, 404)
        self.city.is_enabled = False
        self.city.save()
        self.assertEqual(self.client.get("/api/v1/destinations/").data["count"], 0)

    def test_bad_filters_and_mismatched_city_are_rejected(self):
        for params in ({"city_id": "oops"}, {"country_code": "KR", "city_id": self.jp.pk},
                       {"category": "BAD"}, {"page_size": 101}, {"owner": self.other.pk}):
            with self.subTest(params=params):
                response = self.client.get("/api/v1/destinations/", params)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")

    def test_missing_country_is_distinct_from_empty_results(self):
        self.assertEqual(self.client.get("/api/v1/destinations/?country_code=ZZ").status_code, 404)
        response = self.client.get("/api/v1/destinations/?country_code=JP")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"], [])

    def test_protected_endpoints_require_login(self):
        self.assertEqual(self.client.put(f"/api/v1/destinations/{self.place.pk}/favorite/").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/accounts/me/favorites/").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/destinations/recommendations/").status_code, 401)

    def test_favorite_csrf_idempotency_and_ownership(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        url = f"/api/v1/destinations/{self.place.pk}/favorite/"
        self.assertEqual(client.put(url).status_code, 403)
        csrf = client.get("/api/v1/auth/csrf/").cookies["csrftoken"].value
        for _ in range(2):
            self.assertEqual(client.put(url, HTTP_X_CSRFTOKEN=csrf).status_code, 200)
        self.assertEqual(Favorite.objects.filter(user=self.user).count(), 1)
        Favorite.objects.create(user=self.other, destination=self.place)
        for _ in range(2):
            self.assertEqual(client.delete(url, HTTP_X_CSRFTOKEN=csrf).status_code, 204)
        self.assertEqual(Favorite.objects.filter(user=self.other).count(), 1)
        self.assertEqual(Favorite.objects.filter(user=self.user).count(), 0)

    def test_favorite_cannot_select_another_owner_in_body(self):
        self.client.force_login(self.user)
        response = self.client.put(f"/api/v1/destinations/{self.place.pk}/favorite/", {"user": self.other.pk})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Favorite.objects.exists())

    def test_unavailable_favorite_is_redacted_and_can_be_removed(self):
        Favorite.objects.create(user=self.user, destination=self.place)
        Favorite.objects.create(user=self.other, destination=self.recommend)
        self.place.is_active = False
        self.place.save()
        self.client.force_login(self.user)
        response = self.client.get("/api/v1/accounts/me/favorites/")
        self.assertEqual(response.data["count"], 1)
        self.assertIsNone(response.data["results"][0]["destination"])
        self.assertFalse(response.data["results"][0]["available"])
        self.assertEqual(self.client.delete(f"/api/v1/destinations/{self.place.pk}/favorite/").status_code, 204)

    def test_favorite_unique_and_deletion_policies(self):
        Favorite.objects.create(user=self.user, destination=self.place)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Favorite.objects.create(user=self.user, destination=self.place)
        with self.assertRaises(ProtectedError):
            self.place.delete()
        self.user.delete()
        self.assertFalse(Favorite.objects.exists())

    def test_destination_identity_and_coordinates_are_database_constraints(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Destination.objects.create(provider="TOURAPI", external_id="123")
        for values in ({"latitude": 91}, {"longitude": None}):
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                Destination.objects.filter(pk=self.place.pk).update(**values)
        with self.assertRaises(ProtectedError):
            self.city.delete()

    def test_recommendations_use_only_own_favorites_and_exclude_already_saved(self):
        self.client.force_login(self.user)
        Favorite.objects.create(user=self.user, destination=self.place)
        Favorite.objects.create(user=self.other, destination=self.nature)
        response = self.client.get("/api/v1/destinations/recommendations/?country_code=KR&limit=1")
        self.assertEqual(response.status_code, 200)
        result = response.data["results"][0]
        self.assertEqual(result["id"], self.recommend.pk)
        self.assertEqual(result["score"], 1)
        self.assertTrue(result["personalized"])
        self.assertIn("1개", result["reasons"][0])

    def test_recommendations_use_only_own_profile_and_combine_favorites(self):
        from accounts.models import TravelProfile
        TravelProfile.objects.create(user=self.user, preferred_categories=["CULTURE"])
        TravelProfile.objects.create(user=self.other, preferred_categories=["ATTRACTION"])
        Favorite.objects.create(user=self.user, destination=self.place)
        self.client.force_login(self.user)
        results = self.client.get("/api/v1/destinations/recommendations/").data["results"]
        self.assertEqual(results[0]["id"], self.recommend.pk)
        self.assertEqual(results[0]["score"], 4)
        self.assertEqual(len(results[0]["reasons"]), 3)
        self.assertIn("지역의 장소", results[0]["reasons"][-1])
        self.assertEqual(next(row for row in results if row["id"] == self.nature.pk)["score"], 0)

    def test_other_profile_does_not_personalize_cold_start_or_create_profile(self):
        from accounts.models import TravelProfile
        TravelProfile.objects.create(user=self.other, preferred_categories=["CULTURE"])
        self.client.force_login(self.user)
        results = self.client.get("/api/v1/destinations/recommendations/").data["results"]
        self.assertTrue(all(row["score"] == 0 for row in results))
        self.assertFalse(TravelProfile.objects.filter(user=self.user).exists())

    def test_recommendation_cold_start_and_region_filter(self):
        self.client.force_login(self.user)
        response = self.client.get("/api/v1/destinations/recommendations/?country_code=KR")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(all(row["score"] == 0 and not row["personalized"] for row in response.data["results"]))
        self.assertEqual(self.client.get("/api/v1/destinations/recommendations/?country_code=JP").data["results"], [])
        self.assertEqual(self.client.get("/api/v1/destinations/recommendations/?limit=51").status_code, 400)


class CollectionTests(TestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    def row(self, identifier="900001"):
        return {"contentid": identifier, "contenttypeid": "12", "title": "합성 수집 장소 " + identifier,
                "addr1": "합성 주소 " + identifier, "mapx": "127.12345678", "mapy": "37.12345678",
                "firstimage": "excluded-image", "overview": "excluded-description"}

    def test_normalization_keeps_only_allowed_fields(self):
        result = normalize_place(self.row(), "12")
        self.assertEqual(result["latitude"], "37.123457")
        self.assertNotIn("firstimage", result)
        self.assertNotIn("overview", result)
        for changes in ({"mapx": "NaN"}, {"mapy": "91"}, {"title": ""}, {"contentid": "fake"}):
            self.assertIsNone(normalize_place(self.row() | changes, "12"))

    @patch.dict(os.environ, {"DATA_GO_KR_KEY": ""})
    def test_missing_key_fails_before_network(self):
        with patch("destinations.tourapi.build_opener") as opener, self.assertRaises(CommandError):
            call_command("collect_tourapi", verbosity=0)
        opener.assert_not_called()

    @patch.dict(os.environ, {"DATA_GO_KR_KEY": "synthetic-key"})
    def test_fixture_reload_preserves_existing_favorite_ids(self):
        def fetch(key, region, kind, page):
            return ([self.row(), self.row(), self.row("900002")], 3) if kind == "12" else ([], 0)
        with tempfile.TemporaryDirectory() as temp, patch(
            "destinations.management.commands.collect_tourapi.fetch_page", side_effect=fetch):
            output = Path(temp) / "places.json"
            call_command("collect_tourapi", output=str(output), minimum=2, limit=2, region=["11"], verbosity=0)
            fixture = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(len(fixture), 2)
            self.assertTrue(all(row["model"] == "destinations.destination" for row in fixture))
            self.assertNotIn("excluded-image", output.read_text(encoding="utf-8"))
            self.assertFalse(Destination.objects.exists())
            call_command("load_tourapi_fixture", str(output), verbosity=0)
            user = get_user_model().objects.create_user(username="fixture-test", nickname="합성")
            place = Destination.objects.get(external_id="900001")
            Favorite.objects.create(user=user, destination=place)
            original_pk = place.pk
            call_command("load_tourapi_fixture", str(output), verbosity=0)
            self.assertEqual(Destination.objects.count(), 2)
            self.assertEqual(City.objects.count(), 1)
            self.assertEqual(Favorite.objects.get(user=user).destination_id, original_pk)
            call_command("check_destination_data", minimum=2, verbosity=0)
            with self.assertRaises(CommandError):
                call_command("check_destination_data", minimum=500, verbosity=0)

    @patch.dict(os.environ, {"DATA_GO_KR_KEY": "synthetic-key"})
    def test_reloading_fixture_keeps_existing_city_settings(self):
        city = City.objects.create(
            country_id="KR", city_key="kr-seoul", name_ko="기존 서울", name_local="Existing name",
            admin_area="Existing area", timezone="Asia/Seoul", latitude="37.5", longitude="127.0",
            is_enabled=False,
        )
        updated_at = city.updated_at
        with tempfile.TemporaryDirectory() as temp, patch(
            "destinations.management.commands.collect_tourapi.fetch_page", return_value=([self.row()], 1)
        ):
            output = Path(temp) / "places.json"
            call_command("collect_tourapi", output=str(output), minimum=1, limit=1, region=["11"], verbosity=0)

            call_command("loaddata", str(output), verbosity=0)
            self.assertEqual(Destination.objects.get().city_id, city.pk)
            rows = json.loads(output.read_text(encoding="utf-8"))
            rows.insert(0, {"model": "destinations.city", "fields": {
                "country": "KR", "city_key": "kr-seoul", "name_ko": "서울", "is_enabled": True,
            }})
            legacy = Path(temp) / "legacy.json"
            legacy.write_text(json.dumps(rows), encoding="utf-8")
            call_command("load_tourapi_fixture", str(legacy), verbosity=0)

        city.refresh_from_db()
        self.assertEqual(City.objects.count(), 1)
        self.assertEqual(city.name_ko, "기존 서울")
        self.assertEqual(city.name_local, "Existing name")
        self.assertEqual(city.admin_area, "Existing area")
        self.assertEqual(str(city.latitude), "37.500000")
        self.assertEqual(str(city.longitude), "127.000000")
        self.assertFalse(city.is_enabled)
        self.assertEqual(city.updated_at, updated_at)

    def test_loader_rolls_back_new_city_on_invalid_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Path(temp) / "invalid.json"
            fixture.write_text(json.dumps([{"model": "destinations.destination", "fields": {
                "provider": "TOURAPI", "external_id": "1", "city": ["KR", "kr-seoul"],
                "latitude": "invalid",
            }}]), encoding="utf-8")
            with self.assertRaises(CommandError):
                call_command("load_tourapi_fixture", str(fixture), verbosity=0)
        self.assertFalse(City.objects.exists())
        self.assertFalse(Destination.objects.exists())

    @patch.dict(os.environ, {"DATA_GO_KR_KEY": "synthetic-key"})
    def test_insufficient_collection_preserves_existing_fixture(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "destinations.management.commands.collect_tourapi.fetch_page", return_value=([], 0)):
            output = Path(temp) / "places.json"
            output.write_text("previous", encoding="utf-8")
            with self.assertRaises(CommandError):
                call_command("collect_tourapi", output=str(output), minimum=500, region=["11"], verbosity=0)
            self.assertEqual(output.read_text(encoding="utf-8"), "previous")


class CollectionSafetyTests(SimpleTestCase):
    def test_http_error_does_not_reveal_key_or_url(self):
        error = HTTPError("https://example.invalid?serviceKey=secret-key", 403, "secret-key", {}, None)
        with patch("destinations.tourapi.build_opener") as opener:
            opener.return_value.open.side_effect = error
            with self.assertRaises(CollectionError) as caught:
                fetch_page("secret-key", "11", "12", 1)
            self.assertNotIn("secret-key", str(caught.exception))
            self.assertNotIn("https://", str(caught.exception))

    def test_followup_migration_depends_on_existing_user_and_master(self):
        loader = MigrationLoader(None)
        plan = loader.graph.forwards_plan(("destinations", "0002_destination_favorite"))
        self.assertIn(("accounts", "0001_initial"), plan)
        self.assertIn(("destinations", "0001_initial"), plan)
        self.assertEqual(plan[-1], ("destinations", "0002_destination_favorite"))
