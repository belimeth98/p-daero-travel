import json
import tempfile
from io import BytesIO
from urllib.error import HTTPError
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core import serializers
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from destinations.catalog import catalog_queryset, public_place
from destinations.content import CONTENT_POLICY, SOURCE_URL, description_text, image_url, normalize_content
from destinations.management.commands.sync_destination_content import save_content
from destinations.models import City, Destination, DestinationContent
from integrations.policies import DataUse
from destinations.tourapi import CollectionLimitError
from destinations.enrichment import tour_request
from django.core.management.base import CommandError

IMAGE = 'https://tong.visitkorea.or.kr/cms/resource/00/0000000/123456_image2_1.jpg'


class ContentNormalizationTests(SimpleTestCase):
    def test_quota_response_is_not_retried(self):
        failure = HTTPError('https://apis.data.go.kr/', 429, 'limit', {}, BytesIO(b'quota'))
        with patch('destinations.enrichment.build_opener') as opener:
            opener.return_value.open.side_effect = failure
            with self.assertRaises(CollectionLimitError) as error:
                tour_request('synthetic-key', 'detailCommon2', contentId='123')
            self.assertEqual(opener.return_value.open.call_count, 1)
            self.assertNotIn('synthetic-key', str(error.exception))

    def test_html_is_plain_text_and_script_content_is_removed(self):
        self.assertEqual(description_text('<p>공원 &amp; 산책</p><script>alert(1)</script><br>자연 관찰'),
                         '공원 & 산책\n\n자연 관찰')
        self.assertEqual(description_text('a' * 20001), '')

    def test_only_approved_public_image_urls_and_licenses_survive(self):
        self.assertEqual(image_url(IMAGE.replace('https:', 'http:')), IMAGE)
        for value in ('javascript:alert(1)', 'https://evil.example/image.jpg', IMAGE + '?key=secret',
                      'https://user:password@tong.visitkorea.or.kr/cms/resource/a.jpg'):
            self.assertEqual(image_url(value), '')
        row = {'contentid': '123', 'title': '합성 공원', 'overview': '<p>소개</p>',
               'firstimage': IMAGE, 'cpyrhtDivCd': 'Type3'}
        values = normalize_content(row, '123', timezone.now())
        self.assertEqual(values['image_license_code'], 'Type3')
        self.assertEqual(values['description'], '소개')
        self.assertEqual(normalize_content({**row, 'cpyrhtDivCd': 'Type4'}, '123', timezone.now())['image_url'], '')
        with self.assertRaises(ValueError):
            normalize_content(row, '456', timezone.now())

    def test_media_is_neither_ai_input_nor_calculation_input(self):
        for field in ('description', 'image_url'):
            self.assertTrue(CONTENT_POLICY.allows(field, DataUse.DISPLAY))
            self.assertFalse(CONTENT_POLICY.allows(field, DataUse.AI_EXPORT))
            self.assertFalse(CONTENT_POLICY.allows(field, DataUse.CALCULATE))


class ContentStorageTests(TestCase):
    fixtures = [str(Path(settings.BASE_DIR) / 'fixtures/regions.json')]

    @classmethod
    def setUpTestData(cls):
        cls.city = City.objects.create(country_id='KR', city_key='synthetic-media', name_ko='합성도시', timezone='Asia/Seoul')
        cls.place = Destination.objects.create(provider='TOURAPI', external_id='123', city=cls.city,
                                               name='합성 공원', category_code='ATTRACTION')

    def values(self):
        return normalize_content({'contentid': '123', 'title': '합성 공원', 'overview': '공원 소개문',
                                  'firstimage': IMAGE, 'cpyrhtDivCd': 'Type3'}, '123', timezone.now())

    def test_existing_place_id_is_preserved_and_load_is_idempotent(self):
        save_content(self.place.pk, self.values())
        serialized = serializers.serialize('json', DestinationContent.objects.all(),
                         use_natural_foreign_keys=True, use_natural_primary_keys=True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'media.json'
            path.write_text(serialized, encoding='utf-8')
            DestinationContent.objects.all().delete()
            call_command('loaddata', str(path), stdout=StringIO())
            call_command('loaddata', str(path), stdout=StringIO())
        self.assertEqual(DestinationContent.objects.count(), 1)
        self.assertEqual(DestinationContent.objects.get().destination_id, self.place.pk)
        self.assertEqual(Destination.objects.get().name, '합성 공원')

    def test_invalid_values_do_not_create_partial_records(self):
        values = self.values()
        values['image_license_code'] = 'UNKNOWN'
        with self.assertRaises(ValidationError):
            save_content(self.place.pk, values)
        self.assertFalse(DestinationContent.objects.exists())

    def test_api_projection_has_description_and_license_and_no_n_plus_one(self):
        save_content(self.place.pk, self.values())
        Destination.objects.create(provider='TOURAPI', external_id='124', city=self.city, name='합성 산')
        with self.assertNumQueries(1):
            rows = [public_place(p) for p in catalog_queryset().order_by('id')]
        self.assertEqual(rows[0]['description'], '공원 소개문')
        self.assertEqual(rows[0]['image_url'], IMAGE)
        self.assertIn('변경금지', rows[0]['image_license'])
        self.assertIsNone(rows[1]['image_url'])
        DestinationContent.objects.filter(destination=self.place).update(image_license_code='UNKNOWN')
        self.assertIsNone(public_place(catalog_queryset().get(pk=self.place.pk))['image_url'])

    def test_collection_uses_approved_fields_only(self):
        row = {'contentid': '123', 'title': '합성 공원', 'overview': '<p>공원 소개문</p>',
               'firstimage': IMAGE, 'cpyrhtDivCd': 'Type1', 'unreviewed_field': 'must not persist'}
        with tempfile.TemporaryDirectory() as folder, patch.dict('os.environ', DATA_GO_KR_KEY='synthetic'), patch(
                'destinations.management.commands.sync_destination_content.tour_request', return_value=([row], 1)):
            output = Path(folder) / 'content.json'
            call_command('sync_destination_content', limit=1, workers=1, export=output, stdout=StringIO())
            self.assertNotIn('must not persist', output.read_text(encoding='utf-8'))
            self.assertNotIn('synthetic', output.read_text(encoding='utf-8'))
        self.assertEqual(DestinationContent.objects.get().description, '공원 소개문')

    def test_quota_stop_preserves_completed_content_and_exports_resume_state(self):
        save_content(self.place.pk, self.values())
        with tempfile.TemporaryDirectory() as folder, patch.dict('os.environ', DATA_GO_KR_KEY='synthetic'), patch(
                'destinations.management.commands.sync_destination_content.fetch_content',
                side_effect=CollectionLimitError('quota')):
            output = Path(folder) / 'content.json'
            with self.assertRaises(CommandError):
                call_command('sync_destination_content', limit=1, workers=1, refresh=True, export=output,
                             stdout=StringIO(), stderr=StringIO())
            self.assertEqual(len(json.loads(output.read_text(encoding='utf-8'))), 1)
            self.assertTrue(json.loads(output.with_suffix('.manifest.json').read_text())['quota_exhausted'])
        self.assertEqual(DestinationContent.objects.get().description, '공원 소개문')
