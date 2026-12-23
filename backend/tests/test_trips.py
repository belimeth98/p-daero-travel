import os
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from accounts.models import TravelProfile
from destinations.models import City, Country, Currency
from trips.models import Trip


class TripApiTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.user = users.create_user(username="planner", nickname="계획자")
        cls.other = users.create_user(username="visitor", nickname="방문자")
        cls.krw = Currency.objects.create(code="KRW", name="원", minor_units=0)
        cls.jpy = Currency.objects.create(code="JPY", name="엔", minor_units=0)
        korea = Country.objects.create(code="KR", name_ko="한국", default_currency=cls.krw)
        japan = Country.objects.create(code="JP", name_ko="일본", default_currency=cls.jpy)
        cls.seoul = City.objects.create(country=korea, city_key="seoul", name_ko="서울", timezone="Asia/Seoul")
        cls.tokyo = City.objects.create(country=japan, city_key="tokyo", name_ko="도쿄", timezone="Asia/Tokyo")
        cls.list_url = reverse("trip-list")

    def setUp(self):
        self.client.force_login(self.user)
        # backend/.env may hold a real key; tests that need the lookup stub it themselves.
        env = patch.dict(os.environ, {"KAKAO_REST_API_KEY": ""})
        env.start()
        self.addCleanup(env.stop)

    def trip_payload(self, **overrides):
        return {
            "title": "테스트 여행", "start_date": "2027-01-05", "duration_days": 3,
            "base_currency_code": "KRW", "city_ids": [self.seoul.pk], **overrides,
        }

    def create_trip(self, **overrides):
        response = self.client.post(self.list_url, self.trip_payload(**overrides), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def trip_url(self, trip):
        return reverse("trip-detail", args=[trip["id"]])


class TripCrudTests(TripApiTestCase):
    def test_create_uses_session_owner_and_ordered_cities_and_snapshots_profile(self):
        TravelProfile.objects.create(user=self.user, base_currency=self.krw, fuel_type="DIESEL",
                                     fuel_efficiency_km_per_l="15.5")
        cities = [self.seoul.pk, self.tokyo.pk, self.seoul.pk]
        data = self.create_trip(city_ids=cities, user_id=self.other.pk, plan_version=50,
                                departure_city_id=self.seoul.pk, allowed_modes=["BUS", "BUS", "RAIL"])
        self.assertEqual(data["city_ids"], cities)
        self.assertEqual([city["visit_order"] for city in data["cities"]], [1, 2, 3])
        self.assertEqual(data["trip_type"], "INTERNATIONAL")
        self.assertEqual(data["end_date"], "2027-01-07")
        self.assertEqual(data["fuel_efficiency_km_per_l"], "15.500")
        self.assertEqual(data["fuel_type"], "DIESEL")
        self.assertEqual(data["allowed_modes"], ["BUS", "RAIL"])
        self.assertEqual(data["plan_version"], 1)
        self.assertEqual(Trip.objects.get().user, self.user)

    def test_owner_scopes_list_detail_update_and_delete(self):
        own_trip = self.create_trip(title="봄 여행", status="PLANNED")
        self.create_trip(title="여름 여행")
        self.client.force_login(self.other)
        foreign_trip = self.create_trip(title="다른 회원 여행")
        self.client.force_login(self.user)
        result = self.client.get(self.list_url, {"q": "여행", "status": "PLANNED"}).data
        self.assertEqual([trip["id"] for trip in result["results"]], [own_trip["id"]])
        self.assertEqual(self.client.get(self.list_url).data["count"], 2)
        self.assertEqual(self.client.get(self.trip_url(own_trip)).status_code, 200)
        url = self.trip_url(foreign_trip)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"expected_plan_version": 1}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"1"').status_code, 404)

    def test_invalid_input_is_not_saved(self):
        disabled = City.objects.create(country=self.seoul.country, city_key="disabled", name_ko="비활성",
                                       timezone="Asia/Seoul", is_enabled=False)
        for field, value in (
            ("city_ids", []), ("city_ids", [disabled.pk]), ("duration_days", 0), ("duration_days", 10000000),
            ("party_size", 0), ("base_currency_code", "XYZ"), ("allowed_modes", ["BOAT"]),
        ):
            with self.subTest(field=field, value=value):
                response = self.client.post(self.list_url, self.trip_payload(**{field: value}), format="json")
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(field, response.data["error"]["fields"])
        self.assertFalse(Trip.objects.exists())

    def test_draft_without_date_and_version_conflicts(self):
        trip = self.create_trip(start_date=None)
        self.assertIsNone(trip["end_date"])
        url = self.trip_url(trip)
        self.assertEqual(self.client.patch(url, {"title": "버전 없음"}, format="json").status_code, 400)
        response = self.client.patch(url, {"status": "PLANNED", "expected_plan_version": 1}, format="json")
        self.assertEqual(response.status_code, 400)
        update = {"start_date": "2027-02-27", "status": "PLANNED", "expected_plan_version": 1}
        response = self.client.patch(url, update, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["plan_version"], 2)
        self.assertEqual(response.data["end_date"], "2027-03-01")
        self.assertTrue(response.data["routes_need_recalculation"])
        self.assertEqual(self.client.patch(url, update, format="json").status_code, 409)

    def test_delete_requires_version_and_cascades_trip_cities(self):
        trip = self.create_trip()
        url = self.trip_url(trip)
        self.assertEqual(self.client.delete(url).status_code, 400)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='W/"1"').status_code, 400)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"2"').status_code, 409)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"1"').status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertFalse(self.seoul.trip_visits.exists())

    def test_session_and_csrf_required(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertEqual(client.get(self.list_url).status_code, 401)
        client.force_login(self.user)
        self.assertEqual(client.post(self.list_url, self.trip_payload(), format="json").status_code, 403)
        token = client.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
        response = client.post(self.list_url, self.trip_payload(), format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201, response.data)


class TripCityTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip()
        self.list_cities = reverse("trip-city-list", args=[self.trip["id"]])

    def city_detail(self, visit_id):
        return reverse("trip-city-detail", args=[self.trip["id"], visit_id])

    def add_visit(self, **overrides):
        data = {"city_id": self.tokyo.pk, "visit_order": 2, "expected_plan_version": 1, **overrides}
        return self.client.post(self.list_cities, data, format="json")

    def test_add_revisit_reorder_and_delete(self):
        new_visit = self.add_visit(city_id=self.seoul.pk)
        self.assertEqual(new_visit.status_code, 201, new_visit.data)
        self.assertEqual(new_visit.data["plan_version"], 2)
        url = self.city_detail(new_visit.data["id"])
        response = self.client.patch(url, {"visit_order": 4, "city_id": self.tokyo.pk,
                                           "expected_plan_version": 2}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["plan_version"], 3)
        data = self.client.get(self.list_cities).data["results"]
        self.assertEqual([(row["city_id"], row["visit_order"]) for row in data],
                         [(self.seoul.pk, 1), (self.tokyo.pk, 4)])
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"3"').status_code, 204)
        trip = self.client.get(self.trip_url(self.trip)).data
        self.assertEqual(trip["city_ids"], [self.seoul.pk])
        self.assertTrue(trip["routes_need_recalculation"])

    def test_rejects_duplicates_last_city_and_stale_updates(self):
        response = self.add_visit(visit_order=1)
        self.assertEqual(response.status_code, 400, response.data)
        url = self.city_detail(self.trip["cities"][0]["id"])
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"1"').status_code, 400)
        self.assertEqual(self.add_visit().status_code, 201)
        self.assertEqual(self.add_visit(visit_order=3).status_code, 409)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"1"').status_code, 409)

    def test_rejects_city_from_other_trip_and_non_owner(self):
        another = self.create_trip()
        url = self.city_detail(another["cities"][0]["id"])
        self.assertEqual(self.client.patch(url, {"visit_order": 4, "expected_plan_version": 1},
                                           format="json").status_code, 404)
        self.assertEqual(self.client.delete(url, HTTP_IF_MATCH='"1"').status_code, 404)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.list_cities).status_code, 404)
        self.assertEqual(self.add_visit().status_code, 404)


class TripCurrencyDefaultTests(TripApiTestCase):
    def test_currency_is_filled_in_when_the_form_does_not_send_it(self):
        for city, expected in ((self.seoul, "KRW"), (self.tokyo, "JPY")):
            data = self.trip_payload(city_ids=[city.pk])
            data.pop("base_currency_code")
            response = self.client.post(self.list_url, data, format="json")
            self.assertEqual(response.status_code, 201, response.data)
            self.assertEqual(response.data["base_currency_code"], expected)
