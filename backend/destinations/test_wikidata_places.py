from django.test import SimpleTestCase

from destinations.management.commands.import_catalog_enrichment import validate_candidate
from destinations.wikidata_places import collect

CITY = {'country': 'JP', 'city_key': 'jp-test', 'latitude': '35.000000', 'longitude': '135.000000'}


def binding(qid, links, ko='', en='', kind='Q5393308', point='Point(135.0 35.0)'):
    row = {'item': {'value': f'http://www.wikidata.org/entity/{qid}'}, 'links': {'value': str(links)},
           'type': {'value': f'http://www.wikidata.org/entity/{kind}'}, 'coord': {'value': point}}
    if ko:
        row['ko'] = {'value': ko}
    if en:
        row['en'] = {'value': en}
    return row


class OverseasPlaceSelectionTests(SimpleTestCase):
    def collect(self, bindings, cities=(CITY,), limit=30):
        return collect(cities, limit=limit, query=lambda _: bindings, pause=0, emit=lambda _: None)

    def test_korean_names_first_within_the_limit(self):
        rows, counts = self.collect([
            binding('Q1', 90, en='English only'), binding('Q2', 5, ko='한글 이름', en='Korean'),
            binding('Q3', 4, ko='다음 곳')], limit=2)
        self.assertEqual([row['external_id'] for row in rows], ['Q2', 'Q3'])
        self.assertEqual(counts, {'jp-test': 2})

    def test_merges_types_and_drops_far_unnamed_and_repeated_places(self):
        second = {**CITY, 'city_key': 'jp-next'}
        rows, counts = self.collect([
            binding('Q1', 9, ko='박물관 절'), binding('Q1', 9, ko='박물관 절', kind='Q33506'),
            binding('Q2', 9), binding('Q3', 9, ko='먼 곳', point='Point(137.0 35.0)')], cities=(CITY, second))
        self.assertEqual([(row['external_id'], row['category_code']) for row in rows], [('Q1', 'CULTURE')])
        self.assertEqual(counts, {'jp-test': 1, 'jp-next': 0})

    def test_keeps_only_well_known_skyscrapers(self):
        rows, _ = self.collect([binding('Q1', 12, ko='업무 빌딩', kind='Q11303'),
                                binding('Q2', 60, ko='이름난 빌딩', kind='Q11303')])
        self.assertEqual([row['external_id'] for row in rows], ['Q2'])

    def test_rows_pass_the_import_validation(self):
        rows, _ = self.collect([binding('Q7', 9, en='Temple')])
        place = validate_candidate({**rows[0], 'fetched_at': '2026-12-23T00:00:00+09:00'})
        self.assertEqual((place.name, place.category_code, place.website_url or ''), ('Temple', 'ATTRACTION', ''))
