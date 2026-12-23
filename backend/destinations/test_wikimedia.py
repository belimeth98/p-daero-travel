import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from destinations.catalog import catalog_queryset, public_place
from destinations.content import with_display_readiness
from destinations.enrichment import CollectionError
from destinations.models import City, Destination, DestinationContent
from destinations.wikimedia import collect, image_url, photo_fields

THUMB = 'https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ab/Park.jpg/960px-Park.jpg'
FILE_PAGE = 'https://commons.wikimedia.org/wiki/File:Park.jpg'


def info(code='CC BY-SA 4.0', artist='<a href="//x">합성 작가</a>', **changes):
    return {'thumburl': THUMB + '?utm_source=commons', 'descriptionurl': FILE_PAGE,
            'extmetadata': {'LicenseShortName': {'value': code}, 'Artist': {'value': artist}}, **changes}


def fake_get(url, params):
    if 'wikidata' in url:
        snak = lambda value: {'mainsnak': {'datavalue': {'value': value}}, 'rank': 'normal'}
        return {'entities': {
            'Q1': {'sitelinks': {'kowiki': {'title': '합성 공원'}}, 'claims': {'P18': [snak('Park.jpg')]}},
            'Q2': {'sitelinks': {}, 'claims': {'P18': [snak('Closed.jpg')]}},
        }}
    if 'wikipedia' in url:
        return {'query': {'pages': [{'title': '합성 공원', 'extract': '합성 공원( )은 공원이다.\n둘째 문단'}]}}
    return {'query': {'pages': [{'title': 'File:Park.jpg', 'imageinfo': [info()]},
                                {'title': 'File:Closed.jpg', 'imageinfo': [info('GFDL 1.2')]}]}}


def run_collect(qids=('Q1', 'Q2')):
    return collect(list(qids), timezone.now(), get=fake_get, pause=0, emit=lambda *_: None)


class WikimediaRuleTests(SimpleTestCase):
    def test_only_attributable_free_photos_are_accepted(self):
        fields = photo_fields(info())
        self.assertEqual(fields['image_url'], THUMB)
        self.assertEqual(fields['image_credit'], '합성 작가')
        for bad in (info('GFDL 1.2'), info('CC BY-NC 4.0'), info(artist=''), info(artist='가' * 301),
                    info(thumburl='https://example.com/a.jpg'), info(descriptionurl='https://example.com/')):
            self.assertEqual(photo_fields(bad), {})
        self.assertEqual(image_url(THUMB.replace('thumb.wikimedia', 'evil.wikimedia')), '')
        self.assertEqual(image_url(THUMB.replace('https:', 'http:')), '')

    def test_first_paragraph_and_licence_filter(self):
        found = run_collect()
        self.assertEqual(list(found), ['Q1'])
        self.assertEqual(found['Q1']['description'], '합성 공원은 공원이다.')


class WikimediaStorageTests(TestCase):
    fixtures = [str(Path(settings.BASE_DIR) / 'fixtures/regions.json')]

    @classmethod
    def setUpTestData(cls):
        cls.city = City.objects.create(country_id='JP', city_key='synthetic-wiki', name_ko='합성도시',
                                       timezone='Asia/Tokyo')
        cls.place = Destination.objects.create(provider='WIKIDATA', external_id='Q1', city=cls.city,
                                               name='합성 공원', category_code='ATTRACTION')
        cls.other = Destination.objects.create(provider='WIKIDATA', external_id='Q2', city=cls.city,
                                               name='가나 탑', category_code='ATTRACTION')

    def sync(self, folder, get=fake_get):
        output = Path(folder) / 'wiki.json'
        with patch('destinations.management.commands.sync_wikimedia_content.collect',
                   lambda qids, stamp, emit: collect(qids, stamp, get=get, pause=0, emit=emit)):
            call_command('sync_wikimedia_content', export=output, stdout=StringIO())
        return output

    def test_command_stores_projects_orders_and_reloads(self):
        with tempfile.TemporaryDirectory() as folder:
            output = self.sync(folder)
            manifest = json.loads(output.with_suffix('.manifest.json').read_text(encoding='utf-8'))
            self.assertEqual((manifest['target_count'], manifest['reference_count']), (2, 1))
            DestinationContent.objects.all().delete()
            call_command('loaddata', str(output), stdout=StringIO())
        row = public_place(catalog_queryset().get(pk=self.place.pk))
        self.assertEqual(row['image_url'], THUMB)
        self.assertEqual(row['image_license'], 'CC BY-SA 4.0')
        self.assertIn('/by-sa/4.0/', row['image_license_url'])
        self.assertEqual(row['description_license'], 'CC BY-SA 4.0')
        self.assertTrue(row['description_source_url'].startswith('https://ko.wikipedia.org/wiki/'))
        self.assertIsNone(public_place(catalog_queryset().get(pk=self.other.pk))['image_url'])
        ordered = with_display_readiness(catalog_queryset()).order_by('-display_readiness', 'name')
        self.assertEqual(ordered.first().pk, self.place.pk)
        self.assertEqual(ordered.first().display_readiness, 2)

    def test_unapproved_licence_is_rejected_and_hidden(self):
        with tempfile.TemporaryDirectory() as folder:
            self.sync(folder)
        record = DestinationContent.objects.get()
        record.image_license_code = 'GFDL 1.2'
        with self.assertRaises(ValidationError):
            record.full_clean()
        DestinationContent.objects.update(image_license_code='GFDL 1.2')
        self.assertIsNone(public_place(catalog_queryset().get(pk=self.place.pk))['image_url'])

    def test_failure_keeps_content_and_withdrawn_source_removes_it(self):
        def broken(url, params):
            raise CollectionError('down')

        def empty(url, params):
            return {'entities': {}} if 'wikidata' in url else {'query': {'pages': []}}

        with tempfile.TemporaryDirectory() as folder:
            self.sync(folder)
            with self.assertRaises(CommandError):
                self.sync(folder, broken)
            self.assertEqual(DestinationContent.objects.count(), 1)
            self.sync(folder, empty)
        self.assertFalse(DestinationContent.objects.exists())
