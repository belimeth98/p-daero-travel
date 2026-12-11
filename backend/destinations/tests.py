from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.migrations.loader import MigrationLoader
from django.db.models.deletion import ProtectedError
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APITestCase

from destinations.models import City, CityServiceSupport, Country, Currency

REGIONS = str(Path(settings.BASE_DIR) / "fixtures" / "regions.json")


class RegionalDataMixin:
    fixtures = [REGIONS]

    @classmethod
    def setUpTestData(cls):
        cls.city = City.objects.create(country_id="KR", city_key="synthetic-city",
                                      name_ko="합성 도시", timezone="Asia/Seoul")


class MasterModelTests(RegionalDataMixin, TestCase):
    def test_seed_codes_currency_precision_and_validation(self):
        self.assertEqual(set(Country.objects.values_list("code", flat=True)),
                         {"KR", "US", "JP", "AU", "IT", "CH", "SG", "TW", "VN"})
        self.assertEqual(Currency.objects.count(), 9)
        for model in (Currency, Country):
            for record in model.objects.all():
                record.full_clean()
        self.assertEqual(Country.objects.get(pk="IT").default_currency_id, "EUR")
        for code in ("KRW", "JPY", "VND"):
            self.assertEqual(Currency.objects.get(pk=code).minor_units, 0)
        self.assertEqual(Currency.objects.get(pk="TWD").minor_units, 2)

    def test_fixture_can_be_loaded_twice_without_duplicates(self):
        call_command("loaddata", REGIONS, verbosity=0)
        self.assertEqual(Currency.objects.count(), 9)
        self.assertEqual(Country.objects.count(), 9)

    def test_currency_precision_is_enforced_in_database(self):
        for invalid in (-1, 5):
            with self.subTest(invalid=invalid), self.assertRaises(IntegrityError), transaction.atomic():
                Currency.objects.filter(pk="KRW").update(minor_units=invalid)

    def test_protect_keeps_referenced_master_rows(self):
        with self.assertRaises(ProtectedError):
            Currency.objects.get(pk="KRW").delete()
        with self.assertRaises(ProtectedError):
            Country.objects.get(pk="KR").delete()

    def test_city_key_is_unique_within_country(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            City.objects.create(country_id="KR", city_key=self.city.city_key,
                                name_ko="중복", timezone="Asia/Seoul")
        City.objects.create(country_id="JP", city_key=self.city.city_key,
                            name_ko="다른 국가", timezone="Asia/Tokyo")

    def test_coordinate_pair_and_ranges_are_enforced_in_database(self):
        for lat, lon in ((1, None), (None, 1), (91, 0), (-91, 0), (0, 181), (0, -181)):
            with self.subTest(lat=lat, lon=lon), self.assertRaises(IntegrityError), transaction.atomic():
                City.objects.filter(pk=self.city.pk).update(latitude=lat, longitude=lon)
        City.objects.filter(pk=self.city.pk).update(latitude=90, longitude=-180)
        self.city.refresh_from_db()
        self.city.full_clean()

    def test_timezone_and_code_validation(self):
        for invalid in ("Invalid/Timezone", "/etc/passwd", "../Seoul"):
            self.city.timezone = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                self.city.full_clean()
        for code in ("krw", "KR", "KRW\n"):
            currency = Currency(code=code, name="합성", minor_units=0)
            with self.subTest(code=code), self.assertRaises(ValidationError):
                currency.full_clean()

    def test_support_defaults_unverified_and_unique(self):
        values = dict(city=self.city, provider="synthetic", service_type="ROUTE", transport_mode="TRANSIT")
        support = CityServiceSupport.objects.create(**values)
        self.assertEqual(support.status, "UNVERIFIED")
        self.assertIsNone(support.verified_at)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CityServiceSupport.objects.create(**values)

    def test_request_status_and_invalid_modes_cannot_be_saved_as_city_support(self):
        base = dict(city=self.city, provider="synthetic", service_type="ROUTE", transport_mode="TRANSIT")
        for changes in ({"status": "WALK_ONLY"}, {"status": "ERROR"},
                        {"transport_mode": "MOTORCYCLE"}, {"transport_mode": "NA"},
                        {"service_type": "MAP"}, {"service_type": "DOMESTIC_FLIGHT"}):
            with self.subTest(changes=changes), self.assertRaises(IntegrityError), transaction.atomic():
                CityServiceSupport.objects.create(**(base | changes))

    def test_city_deletion_cascades_support_only(self):
        CityServiceSupport.objects.create(city=self.city, provider="synthetic", service_type="MAP")
        self.city.delete()
        self.assertFalse(CityServiceSupport.objects.exists())
        self.assertTrue(Country.objects.filter(pk="KR").exists())


class MasterApiTests(RegionalDataMixin, APITestCase):
    def test_public_countries_use_shared_pagination_and_search(self):
        response = self.client.get("/api/v1/countries/?page_size=2")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 9)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertIsNotNone(response.data["next"])
        response = self.client.get("/api/v1/countries/?search=대한")
        self.assertEqual(response.data["results"], [
            {"code": "KR", "name_ko": "대한민국", "default_currency_code": "KRW"}])

    def test_currency_list_has_precision_and_hides_inactive(self):
        Currency.objects.filter(pk="USD").update(is_active=False)
        response = self.client.get("/api/v1/currencies/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 8)
        self.assertNotIn("USD", [item["code"] for item in response.data["results"]])
        self.assertIn({"code": "KRW", "name": "대한민국 원", "minor_units": 0}, response.data["results"])

    def test_cities_are_scoped_searchable_and_decimal_strings(self):
        City.objects.create(country_id="JP", city_key="other", name_ko="합성 도시", timezone="Asia/Tokyo")
        self.city.latitude, self.city.longitude = Decimal("10.123456"), Decimal("20.123456")
        self.city.save()
        response = self.client.get("/api/v1/countries/KR/cities/?search=합성")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        city = response.json()["results"][0]
        self.assertEqual(city["country_code"], "KR")
        self.assertEqual(city["timezone"], "Asia/Seoul")
        self.assertEqual(city["latitude"], "10.123456")

    def test_empty_cities_and_support_are_successful_empty_lists(self):
        for url in ("/api/v1/countries/US/cities/", f"/api/v1/cities/{self.city.pk}/service-support/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["results"], [])

    def test_unknown_parents_return_common_404(self):
        for url in ("/api/v1/countries/ZZ/cities/", "/api/v1/cities/999999/service-support/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 404)
                self.assertIn("error", response.data)

    def test_disabled_country_is_not_selectable_or_visible_through_children(self):
        Country.objects.filter(pk="KR").update(is_enabled=False)
        response = self.client.get("/api/v1/countries/")
        self.assertEqual(response.data["count"], 8)
        self.assertEqual(self.client.get("/api/v1/countries/KR/cities/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/cities/{self.city.pk}/service-support/").status_code, 404)

    def test_disabled_city_is_not_selectable(self):
        City.objects.filter(pk=self.city.pk).update(is_enabled=False)
        self.assertEqual(self.client.get("/api/v1/countries/KR/cities/").data["count"], 0)
        self.assertEqual(self.client.get(f"/api/v1/cities/{self.city.pk}/service-support/").status_code, 404)

    def test_support_filters_and_technical_success_do_not_grant_permission(self):
        CityServiceSupport.objects.create(city=self.city, provider="synthetic", service_type="ROUTE",
                                          transport_mode="TRANSIT", status="SUPPORTED")
        CityServiceSupport.objects.create(city=self.city, provider="other", service_type="MAP")
        response = self.client.get(f"/api/v1/cities/{self.city.pk}/service-support/?mode=TRANSIT&provider=synthetic")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        support = response.data["results"][0]
        self.assertEqual(support["status"], "SUPPORTED")
        self.assertEqual(support["operation_policy"],
                         {"status": "UNVERIFIED", "automatic_lookup_allowed": False})

    def test_invalid_filters_return_common_validation_error(self):
        for url in (f"/api/v1/cities/{self.city.pk}/service-support/?mode=MOTORCYCLE",
                    "/api/v1/countries/?sort=secret", "/api/v1/currencies/?provider=unknown"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")

    def test_all_master_endpoints_reject_writes(self):
        for url in ("/api/v1/countries/", "/api/v1/currencies/", "/api/v1/countries/KR/cities/",
                    f"/api/v1/cities/{self.city.pk}/service-support/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, {}).status_code, 405)


class MigrationDependencyTests(SimpleTestCase):
    def test_regional_master_does_not_depend_on_accounts(self):
        loader = MigrationLoader(None)
        plan = loader.graph.forwards_plan(("destinations", "0001_initial"))
        self.assertEqual(plan, [("destinations", "0001_initial")])
        state = loader.project_state([("destinations", "0001_initial")])
        self.assertEqual(set(state.models), {("destinations", name) for name in
                                           ("currency", "country", "city", "cityservicesupport")})
