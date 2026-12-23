"""1차 테스트 기록 TC-005·010: 찜한 지역 우선 추천과 주변 장소."""
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from destinations.models import City, Destination, Favorite


def place(city, key, name, category="ATTRACTION", lat=None, lon=None):
    return Destination.objects.create(provider="TOURAPI", external_id=key, city=city, name=name, category_code=category,
                                      latitude=lat, longitude=lon)


class RegionRecommendationTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="region-user", nickname="지역")
        cls.busan = City.objects.create(country_id="KR", city_key="rg-busan", name_ko="합성부산", timezone="Asia/Seoul")
        cls.seoul = City.objects.create(country_id="KR", city_key="rg-seoul", name_ko="합성서울", timezone="Asia/Seoul")
        cls.liked = place(cls.busan, "rg1", "가 찜한 장소")
        cls.nearby = [place(cls.busan, f"rg-b{i}", f"합성부산 {i}") for i in range(3)]
        cls.faraway = [place(cls.seoul, f"rg-s{i}", f"가가 합성서울 {i}") for i in range(3)]
        Favorite.objects.create(user=cls.user, destination=cls.liked)

    def recommend(self, **params):
        self.client.force_login(self.user)
        return self.client.get("/api/v1/destinations/recommendations/", params).data["results"]

    def test_enough_candidates_in_the_favorited_region_leave_other_regions_out(self):
        results = self.recommend(limit=3)
        self.assertEqual({row["city_name"] for row in results}, {"합성부산"})
        self.assertTrue(all("합성부산" in " ".join(row["reasons"]) for row in results))

    def test_other_regions_fill_in_when_the_region_has_too_few_places_and_rank_after_it(self):
        results = self.recommend(limit=5)
        self.assertEqual([row["city_name"] for row in results[:3]], ["합성부산"] * 3)
        self.assertEqual({row["city_name"] for row in results[3:]}, {"합성서울"})

    def test_explicit_region_filter_is_respected(self):
        results = self.recommend(city_id=self.seoul.pk, limit=3)
        self.assertEqual({row["city_name"] for row in results}, {"합성서울"})


class NearbyPlaceTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    @classmethod
    def setUpTestData(cls):
        cls.city = City.objects.create(country_id="KR", city_key="nb-city", name_ko="합성도시", timezone="Asia/Seoul")
        cls.origin = place(cls.city, "nb0", "기준 장소", lat="35.158700", lon="129.160400")
        cls.close = place(cls.city, "nb1", "가까운 곳", lat="35.160000", lon="129.162000")
        cls.nearer = place(cls.city, "nb2", "더 가까운 곳", lat="35.158900", lon="129.160600")
        cls.far = place(cls.city, "nb3", "먼 곳", lat="35.098000", lon="128.966000")
        cls.no_coordinates = place(cls.city, "nb4", "좌표 없음")

    def nearby(self, pk):
        return self.client.get(f"/api/v1/destinations/{pk}/nearby/")

    def test_nearest_places_come_first_and_far_or_unlocated_places_are_left_out(self):
        response = self.nearby(self.origin.pk)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data["results"]], [self.nearer.pk, self.close.pk])
        self.assertTrue(response.data["results"][0]["distance_m"] < response.data["results"][1]["distance_m"])
        self.assertNotIn(self.origin.pk, [row["id"] for row in response.data["results"]])

    def test_place_without_coordinates_or_unknown_place(self):
        self.assertEqual(self.nearby(self.no_coordinates.pk).data, {"results": [], "count": 0})
        self.assertEqual(self.nearby(999999).status_code, 404)
