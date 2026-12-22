from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from rest_framework.test import APITestCase

from destinations.models import City, Destination, DestinationContent
from destinations.tourapi import CollectionLimitError

URL = 'https://tong.visitkorea.or.kr/cms/resource/00/123456_image2_1.jpg'


@patch.dict('os.environ', {'DATA_GO_KR_KEY': 'synthetic-key'})
class DestinationPhotoTests(APITestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    def setUp(self):
        cache.clear()
        self.city = City.objects.create(country_id='KR', city_key='photo-test', name_ko='합성도시')
        self.place = self.create('123456')

    def create(self, external_id, provider='TOURAPI'):
        return Destination.objects.create(provider=provider, external_id=external_id, city=self.city,
                                          category_code='FOOD', name=f'합성 {external_id}')

    def get(self, place):
        return self.client.get(f'/api/v1/destinations/{place.pk}/photo/')

    def row(self, **changes):
        return ([{'contentid': '123456', 'title': '합성', 'firstimage': URL, 'cpyrhtDivCd': 'Type1', **changes}], 1)

    def test_licensed_photo_is_returned_cached_and_not_stored(self):
        with patch('destinations.photo.tour_request', return_value=self.row()) as call:
            first = self.get(self.place)
            second = self.get(self.place)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data['image_url'], URL)
        self.assertEqual(first.data['image_license_code'], 'Type1')
        self.assertTrue(first.data['image_license_url'])
        self.assertEqual(second.data, first.data)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(DestinationContent.objects.count(), 0)

    def test_unlicensed_missing_or_foreign_photo_is_empty(self):
        for changes in ({'cpyrhtDivCd': 'Type2'}, {'firstimage': ''},
                        {'firstimage': 'https://invalid.example/a.jpg'}, {'contentid': '999'}):
            cache.clear()
            with patch('destinations.photo.tour_request', return_value=self.row(**changes)):
                response = self.get(self.place)
            self.assertEqual(response.status_code, 200)
            self.assertIsNone(response.data['image_url'], changes)

    def test_quota_error_pauses_further_calls(self):
        other = self.create('654321')
        with patch('destinations.photo.tour_request', side_effect=CollectionLimitError('limit')) as call:
            self.assertIsNone(self.get(self.place).data['image_url'])
            self.assertIsNone(self.get(other).data['image_url'])
        self.assertEqual(call.call_count, 1)

    def test_stored_photo_or_unlinked_source_makes_no_call(self):
        DestinationContent.objects.create(
            destination=self.place, provider='TOURAPI', source_external_id='123456', image_url=URL,
            image_source_url=URL, image_credit='합성 출처', image_license_code='Type1')
        unlinked = self.create('museum-1', provider='KR_MUSEUM')
        with patch('destinations.photo.tour_request') as call:
            for place in (self.place, unlinked):
                self.assertIsNone(self.get(place).data['image_url'])
        call.assert_not_called()
