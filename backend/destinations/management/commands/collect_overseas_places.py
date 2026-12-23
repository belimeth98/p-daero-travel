import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from destinations.enrichment import CollectionError
from destinations.wikidata_places import MIN_SITELINKS, collect


class Command(BaseCommand):
    help = '해외 도시의 관광지·문화시설 후보를 Wikidata에서 수집합니다. DB는 변경하지 않습니다.'

    def add_arguments(self, parser):
        parser.add_argument('--output', type=Path, default=Path('fixtures/overseas_candidates.json'))
        parser.add_argument('--limit', type=int, default=30)

    def handle(self, *args, **options):
        if not 1 <= options['limit'] <= 50:
            raise CommandError('도시당 1~50곳 범위를 사용하세요.')
        fixture = Path(settings.BASE_DIR) / 'fixtures/overseas_cities.json'
        cities = [row['fields'] for row in json.loads(fixture.read_text(encoding='utf-8'))]
        try:
            rows, counts = collect(cities, limit=options['limit'], emit=self.stdout.write)
        except CollectionError as exc:
            raise CommandError(str(exc)) from None
        stamp = timezone.now().isoformat()
        for row in rows:
            row['fetched_at'] = stamp
        encoded = (json.dumps(rows, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        output = options['output']
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(encoded)
        manifest = {
            'source': 'https://query.wikidata.org/', 'license': 'CC0', 'collected_at': stamp,
            'sha256': hashlib.sha256(encoded).hexdigest(), 'cities': counts,
            'limit_per_city': options['limit'], 'min_sitelinks': MIN_SITELINKS,
            'excluded_fields': ['photos', 'description', 'website_url', 'raw_response'],
        }
        output.with_suffix('.manifest.json').write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        self.stdout.write(f'수집 후보 {len(rows)}건. 검토 후 import_catalog_enrichment로 반영하세요.')
