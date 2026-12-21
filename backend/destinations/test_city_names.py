from io import StringIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from .city_names import canonical_city_name
from .enrichment import domestic_city
from .models import City, Destination, Favorite


class CityNameRulesTests(SimpleTestCase):
    def test_domestic_names_use_known_full_administrative_labels(self):
        for key, short, expected in (
            ("kr-seoul", "서울", "서울특별시"), ("kr-daejeon", "대전", "대전광역시"),
            ("kr-suwon", "수원", "경기도 수원시"), ("kr-jeju", "제주", "제주특별자치도 제주시"),
            ("kr-seogwipo", "서귀포", "제주특별자치도 서귀포시"),
        ):
            self.assertEqual(canonical_city_name("KR", key, short), expected)
            self.assertEqual(canonical_city_name("KR", key, expected), expected)
        self.assertEqual(canonical_city_name("KR", "local", "고성군", "강원특별자치도"), "강원특별자치도 고성군")
        self.assertEqual(canonical_city_name("KR", "local", "고성군", "경상남도"), "경상남도 고성군")
        self.assertEqual(canonical_city_name("JP", "jp-tokyo", "도쿄", "Tokyo"), "도쿄")
        self.assertEqual(canonical_city_name("KR", "unknown", "미확인지역"), "미확인지역")

    def test_collection_keeps_city_keys_and_uses_full_names(self):
        self.assertEqual(domestic_city({"addr1": "경기 수원시 테스트로 1"}), ("kr-suwon", "경기도 수원시", "경기도"))
        self.assertEqual(domestic_city({"addr1": "대전 유성구 테스트로 1"}), ("kr-daejeon", "대전광역시", "대전광역시"))


class NormalizeCityNamesTests(TestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    def test_preview_apply_and_rerun_preserve_city_and_favorite_references(self):
        city = City.objects.create(country_id="KR", city_key="kr-suwon", name_ko="수원", name_local="Suwon",
                                   admin_area="경기도", timezone="Asia/Seoul", latitude="37.3", longitude="127.0")
        overseas = City.objects.create(country_id="JP", city_key="jp-tokyo", name_ko="도쿄", timezone="Asia/Tokyo")
        user = get_user_model().objects.create_user(username="synthetic-city-name", nickname="합성")
        place = Destination.objects.create(city=city, provider="TOURAPI", external_id="synthetic-name", name="합성 공원")
        favorite = Favorite.objects.create(user=user, destination=place)
        before = City.objects.values().get(pk=city.pk)
        call_command("normalize_city_names", stdout=StringIO())
        city.refresh_from_db()
        self.assertEqual(city.name_ko, "수원")
        call_command("normalize_city_names", apply=True, stdout=StringIO())
        after = City.objects.values().get(pk=city.pk)
        self.assertEqual(after.pop("name_ko"), "경기도 수원시")
        before.pop("name_ko")
        before.pop("updated_at"); after.pop("updated_at")
        self.assertEqual(before, after)
        self.assertEqual(Destination.objects.get(pk=place.pk).city_id, city.pk)
        self.assertEqual(Favorite.objects.get(pk=favorite.pk).destination_id, place.pk)
        overseas.refresh_from_db()
        self.assertEqual(overseas.name_ko, "도쿄")
        city.refresh_from_db()
        timestamp = city.updated_at
        call_command("normalize_city_names", apply=True, stdout=StringIO())
        city.refresh_from_db()
        self.assertEqual(city.updated_at, timestamp)
        response = self.client.get("/api/v1/countries/KR/cities/", {"search": "수원"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["name_ko"], "경기도 수원시")
        response = self.client.get("/api/v1/destinations/", {"city_id": city.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["city_name"], "경기도 수원시")
