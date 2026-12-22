from pathlib import Path

from django.conf import settings
from rest_framework.test import APITestCase

from destinations.catalog import CATEGORIES
from destinations.models import City, Destination, DestinationContent
from destinations.content import SOURCE_URL


class CatalogOrderingTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    @classmethod
    def setUpTestData(cls):
        cls.city = City.objects.create(country_id="KR", city_key="mix-test", name_ko="합성도시")
        cls.other = City.objects.create(country_id="JP", city_key="mix-test", name_ko="다른도시")
        # A culture-heavy alphabetical list, with duplicate names to exercise ties.
        cls.places = []
        for category, count in (("CULTURE", 6), ("ATTRACTION", 5), ("LEISURE", 4), ("FOOD", 3)):
            for index in range(count):
                cls.places.append(Destination.objects.create(
                    provider="OFFICIAL", external_id=f"mix-{category}-{index}", city=cls.city,
                    category_code=category, name=f"{'가' if category == 'CULTURE' else '나'} 합성 {index // 2}",
                ))
        Destination.objects.create(provider="OFFICIAL", external_id="mix-other", city=cls.other,
                                   category_code="FOOD", name="가 다른나라")

    def listing(self, **params):
        response = self.client.get("/api/v1/destinations/", {"city_id": self.city.pk, **params})
        self.assertEqual(response.status_code, 200)
        return response.data

    def test_balanced_first_page_and_stable_complete_pagination(self):
        first = self.listing(page_size=12)
        self.assertEqual([row["category_code"] for row in first["results"]], list(CATEGORIES) * 3)
        self.assertEqual(first["results"], self.listing(page_size=12)["results"])
        second = self.listing(page_size=12, page=2)
        ids = [row["id"] for row in first["results"] + second["results"]]
        self.assertEqual(first["count"], 18)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), {place.pk for place in self.places})
        self.assertNotIn("category_position", first["results"][0])
        self.assertNotIn("category_order", first["results"][0])

    def test_category_filter_keeps_only_selected_type_in_name_id_order(self):
        rows = self.listing(category="CULTURE", page_size=100)["results"]
        expected = sorted((place for place in self.places if place.category_code == "CULTURE"),
                          key=lambda place: (place.name, place.pk))
        self.assertEqual([row["id"] for row in rows], [place.pk for place in expected])

    def test_search_and_country_filters_apply_before_mixing(self):
        rows = self.listing(country_code="KR", search="나 합성", page_size=100)["results"]
        self.assertEqual(len(rows), 12)
        self.assertEqual([row["category_code"] for row in rows[:9]],
                         ["ATTRACTION", "LEISURE", "FOOD"] * 3)
        self.assertTrue(all(row["country_code"] == "KR" and "나 합성" in row["name"] for row in rows))

    def test_sparse_categories_do_not_drop_or_repeat_places(self):
        Destination.objects.filter(city=self.city, category_code__in=["FOOD", "LEISURE"]).delete()
        rows = self.listing(page_size=100)["results"]
        self.assertEqual(len(rows), 11)
        self.assertEqual([row["category_code"] for row in rows[:10]], ["ATTRACTION", "CULTURE"] * 5)
        self.assertEqual(rows[-1]["category_code"], "CULTURE")
        self.assertEqual(len({row["id"] for row in rows}), 11)

    def content(self, place, *, image=False, has_description=False, **changes):
        url = 'https://tong.visitkorea.or.kr/cms/resource/00/123456_image2_1.jpg'
        return DestinationContent.objects.create(destination=place, **{
            'provider': 'TOURAPI', 'source_external_id': '123456',
            'image_url': url if image else '', 'image_source_url': url if image else '',
            'image_credit': '합성 출처' if image else '', 'image_license_code': 'Type1' if image else '',
            'description': '합성 소개문' if has_description else '',
            'description_source_url': SOURCE_URL if has_description else '', **changes,
        })

    def test_every_place_with_a_photo_leads_before_places_without_one(self):
        culture = [place for place in self.places if place.category_code == 'CULTURE']
        # Reverse the alphabetical order: both, image, description, then no content.
        self.content(culture[5], image=True, has_description=True)
        self.content(culture[4], image=True)
        self.content(culture[3], has_description=True)
        leisure = [place for place in self.places if place.category_code == 'LEISURE']
        self.content(leisure[3], image=True)
        first = self.listing(page_size=12)['results']
        # Photos first (mixed by type), then everything without a photo, mixed again.
        self.assertEqual([row['id'] for row in first[:3]], [culture[5].pk, leisure[3].pk, culture[4].pk])
        self.assertEqual([row['category_code'] for row in first[3:7]], list(CATEGORIES))
        self.assertEqual(first[4]['id'], culture[3].pk)
        everything = self.listing(page_size=100)['results']
        self.assertEqual([bool(row['image_url']) for row in everything], [True] * 3 + [False] * 15)
        self.assertEqual(len({row['id'] for row in everything}), 18)
        filtered = self.listing(category='CULTURE', page_size=100)['results']
        self.assertEqual([row['id'] for row in filtered[:3]], [culture[5].pk, culture[4].pk, culture[3].pk])
        self.assertEqual(len({row['id'] for row in filtered}), len(culture))
        self.assertNotIn('display_readiness', first[0])
        self.assertNotIn('display_image', first[0])
        self.assertNotIn('display_description', first[0])

    def test_unapproved_content_does_not_gain_priority_or_leak_to_response(self):
        culture = [place for place in self.places if place.category_code == 'CULTURE']
        cases = [
            {'image_license_code': 'Type2', 'description_source_url': 'https://invalid.example/'},
            {'provider': 'UNKNOWN'}, {'source_external_id': 'bad-reference'},
            {'image_credit': '', 'description_source_url': ''},
            {'image_source_url': 'https://invalid.example/', 'description_source_url': ''},
        ]
        for place, changes in zip(culture, cases):
            self.content(place, image=True, has_description=True, **changes)
        self.content(culture[5], image=True, has_description=True)
        rows = self.listing(category='CULTURE', page_size=100)['results']
        self.assertEqual(rows[0]['id'], culture[5].pk)
        for row in rows[1:]:
            self.assertFalse(row['image_url'])
            self.assertFalse(row['description'])

    def test_wrong_image_host_and_blank_description_do_not_gain_priority(self):
        culture = [place for place in self.places if place.category_code == 'CULTURE']
        invalid_url = 'https://invalid.example/cms/resource/photo.jpg'
        self.content(culture[4], image=True, has_description=True, image_url=invalid_url,
                     image_source_url=invalid_url, description='   ')
        self.content(culture[5], image=True, image_license_code='Type3')
        rows = self.listing(category='CULTURE', page_size=100)['results']
        self.assertEqual(rows[0]['id'], culture[5].pk)
        remaining = [row['id'] for row in rows[1:]]
        self.assertEqual(remaining, [place.pk for place in sorted(culture[:5], key=lambda p: (p.name, p.pk))])
