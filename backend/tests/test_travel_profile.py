from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import TravelProfile
from accounts.serializers import TravelProfileSerializer
from destinations.models import Country, Currency

User = get_user_model()


class TravelProfileTests(TestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="profile-user", nickname="취향 여행자")
        cls.other = User.objects.create_user(username="other-traveler", nickname="다른 여행자")

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.url = reverse("accounts:travel-profile")

    def csrf_token(self):
        response = self.client.get(reverse("accounts:csrf"))
        return response.cookies[settings.CSRF_COOKIE_NAME].value

    def patch_profile(self, payload, token, *, url=None):
        return self.client.patch(
            url or self.url, payload, format="json", HTTP_X_CSRFTOKEN=token,
        )

    def test_get_returns_defaults_without_writing_to_database(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response.json(), {
            "preferred_categories": [],
            "preferred_modes": [],
            "priority": "BALANCED",
            "departure_country_code": None,
            "base_currency_code": "KRW",
            "fuel_efficiency_km_per_l": "12.000",
            "fuel_type": "GASOLINE",
        })
        self.assertFalse(TravelProfile.objects.exists())

    def test_patch_validates_and_saves_all_preferences_for_session_owner(self):
        other_profile = TravelProfile.objects.create(user=self.other, priority="COMFORT")
        self.client.force_login(self.user)
        response = self.patch_profile({
            "preferred_categories": ["CULTURE", "LEISURE", "CULTURE"],
            "preferred_modes": ["RAIL", "WALK", "RAIL"],
            "priority": "TIME",
            "departure_country_code": "KR",
            "base_currency_code": "JPY",
            "fuel_efficiency_km_per_l": "13.75",
            "fuel_type": "DIESEL",
        }, self.csrf_token(), url=f"{self.url}?user_id={self.other.pk}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "preferred_categories": ["CULTURE", "LEISURE"],
            "preferred_modes": ["RAIL", "WALK"],
            "priority": "TIME",
            "departure_country_code": "KR",
            "base_currency_code": "JPY",
            "fuel_efficiency_km_per_l": "13.750",
            "fuel_type": "DIESEL",
        })
        self.assertEqual(self.client.get(self.url).json(), response.json())
        self.assertTrue(TravelProfile.objects.filter(user=self.user, base_currency_id="JPY").exists())
        other_profile.refresh_from_db()
        self.assertEqual(other_profile.priority, "COMFORT")

    def test_partial_patch_can_clear_optional_values_and_preserves_other_fields(self):
        profile = TravelProfile.objects.create(
            user=self.user, departure_country_id="JP", priority="COMFORT",
        )
        self.client.force_login(self.user)
        response = self.patch_profile({
            "departure_country_code": None, "preferred_modes": ["BUS"],
        }, self.csrf_token())

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["departure_country_code"])
        self.assertEqual(response.json()["priority"], "COMFORT")
        self.assertEqual(response.json()["base_currency_code"], "KRW")
        profile.refresh_from_db()
        self.assertEqual(profile.preferred_modes, ["BUS"])
        self.assertEqual(TravelProfile.objects.count(), 1)

    def test_empty_patch_preserves_defaults_without_creating_profile(self):
        self.client.force_login(self.user)
        response = self.patch_profile({}, self.csrf_token())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), self.client.get(self.url).json())
        self.assertFalse(TravelProfile.objects.exists())

    def test_patch_rejects_disabled_or_unknown_master_codes(self):
        Country.objects.filter(pk="JP").update(is_enabled=False)
        Currency.objects.filter(pk="USD").update(is_active=False)
        self.client.force_login(self.user)
        token = self.csrf_token()
        for country, currency in (("ZZ", "ZZZ"), ("JP", "USD"), ("kr", "usd")):
            with self.subTest(country=country, currency=currency):
                response = self.patch_profile({
                    "departure_country_code": country, "base_currency_code": currency,
                }, token)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    set(response.json()["error"]["fields"]), {"departure_country_code", "base_currency_code"}
                )
        self.assertFalse(TravelProfile.objects.exists())

    def test_cost_priority_is_rejected_and_stored_value_reads_as_balanced(self):
        profile = TravelProfile.objects.create(user=self.user, priority="COST")
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url).json()["priority"], "BALANCED")
        self.assertEqual(self.patch_profile({"priority": "COST"}, self.csrf_token()).status_code, 400)
        profile.refresh_from_db()
        self.assertEqual(profile.priority, "COST")

    def test_patch_rejects_invalid_choices_amounts_and_lists_without_partial_changes(self):
        profile = TravelProfile.objects.create(user=self.user, priority="COMFORT")
        self.client.force_login(self.user)
        token = self.csrf_token()
        invalid_inputs = [
            {"preferred_categories": ["UNKNOWN"], "preferred_modes": ["HOVERCRAFT"],
             "fuel_efficiency_km_per_l": "0"},
            {"preferred_modes": "RAIL", "fuel_type": "KEROSENE"},
            {"priority": "FASTEST", "base_currency_code": None, "fuel_efficiency_km_per_l": "0.0001"},
        ]
        for payload in invalid_inputs:
            with self.subTest(payload=payload):
                response = self.patch_profile(payload, token)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(set(response.json()["error"]["fields"]), set(payload))

        profile.refresh_from_db()
        self.assertEqual(profile.priority, "COMFORT")
        self.assertEqual(profile.preferred_modes, [])

    def test_patch_rejects_owner_and_read_only_fields(self):
        self.client.force_login(self.user)
        response = self.patch_profile(
            {"user_id": self.other.pk, "id": 1, "updated_at": "2026-12-11T00:00:00Z", "priority": "COMFORT"},
            self.csrf_token(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()["error"]["fields"]), {"user_id", "id", "updated_at"})
        self.assertFalse(TravelProfile.objects.exists())

    def test_profile_requires_an_active_session(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.patch_profile({"priority": "COMFORT"}, self.csrf_token()).status_code, 401)
        self.client.force_login(self.user)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertFalse(TravelProfile.objects.exists())

    def test_patch_requires_csrf_and_put_is_not_supported(self):
        self.client.force_login(self.user)
        response = self.client.patch(self.url, {"priority": "COMFORT"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "CSRF_FAILED")
        response = self.client.put(self.url, {}, format="json", HTTP_X_CSRFTOKEN=self.csrf_token())
        self.assertEqual(response.status_code, 405)
        self.assertFalse(TravelProfile.objects.exists())

    def test_first_save_handles_unavailable_default_currency(self):
        Currency.objects.filter(pk="KRW").update(is_active=False)
        self.client.force_login(self.user)
        token = self.csrf_token()
        response = self.patch_profile({"priority": "COMFORT"}, token)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "SERVICE_UNAVAILABLE")
        self.assertFalse(TravelProfile.objects.exists())

        response = self.patch_profile({"priority": "COMFORT", "base_currency_code": "JPY"}, token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["base_currency_code"], "JPY")

    def test_stale_partial_patch_preserves_concurrent_changes_to_omitted_fields(self):
        profile = TravelProfile.objects.create(user=self.user)
        TravelProfile.objects.filter(pk=profile.pk).update(preferred_modes=["RAIL"], base_currency_id="JPY")
        serializer = TravelProfileSerializer(profile, data={"priority": "TIME"}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        self.assertEqual(serializer.data["priority"], "TIME")
        self.assertEqual(serializer.data["preferred_modes"], ["RAIL"])
        self.assertEqual(serializer.data["base_currency_code"], "JPY")

    def test_database_protects_master_references_and_profile_constraints(self):
        currency = Currency.objects.create(code="ZZZ", name="합성 통화", minor_units=0)
        country = Country.objects.create(code="ZZ", name_ko="합성 국가", default_currency_id="KRW")
        profile = TravelProfile.objects.create(
            user=self.user, base_currency=currency, departure_country=country,
        )
        for row in (currency, country):
            with self.subTest(row=row), self.assertRaises(ProtectedError):
                row.delete()
        for values in ({"default_budget": "-1"}, {"fuel_efficiency_km_per_l": "0"}):
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                TravelProfile.objects.filter(pk=profile.pk).update(**values)
        with self.assertRaises(IntegrityError), transaction.atomic():
            TravelProfile.objects.create(user=self.user)
