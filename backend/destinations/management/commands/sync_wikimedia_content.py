"""Stores Korean Wikipedia intros and Commons photo addresses; no raw responses or media files."""
import hashlib
import json
from collections import Counter
from pathlib import Path

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from destinations.catalog import catalog_queryset
from destinations.enrichment import CollectionError
from destinations.models import DestinationContent
from destinations.wikimedia import PROVIDER, collect


class Command(BaseCommand):
    help = 'Wikidata 장소의 한국어 위키백과 소개글과 Commons 사진을 라이선스 확인 후 저장합니다.'

    def add_arguments(self, parser):
        parser.add_argument('--export', type=Path, default=Path('fixtures/wikimedia_content.json'))

    def handle(self, *args, **options):
        places = {place.external_id: place.pk for place in
                  catalog_queryset().filter(provider='WIKIDATA').order_by('external_id')
                  if place.external_id.startswith('Q') and place.external_id[1:].isdigit()}
        try:
            found = collect(list(places), timezone.now(), emit=self.stdout.write)
        except (CollectionError, KeyError, TypeError) as exc:
            raise CommandError(f'수집을 중단했습니다. 저장한 내용은 바꾸지 않았습니다. ({type(exc).__name__})') from None
        with transaction.atomic():
            for qid, place_id in places.items():
                record = DestinationContent.objects.filter(destination_id=place_id).first()
                if record and record.provider != PROVIDER:
                    continue
                if qid not in found:
                    # The source dropped the article, photo or licence: stop showing the old copy.
                    if record:
                        record.delete()
                    continue
                record = record or DestinationContent(destination_id=place_id)
                for key, value in found[qid].items():
                    setattr(record, key, value)
                record.full_clean()
                record.save()
        records = DestinationContent.objects.filter(
            provider=PROVIDER, destination__is_active=True).order_by('source_external_id')
        output = options['export']
        output.parent.mkdir(parents=True, exist_ok=True)
        serialized = serializers.serialize('json', records, use_natural_foreign_keys=True,
                                           use_natural_primary_keys=True, ensure_ascii=False, indent=2)
        output.write_bytes((serialized + '\n').encode('utf-8'))
        summary = {
            'sources': ['https://ko.wikipedia.org/', 'https://commons.wikimedia.org/'],
            'collected_at': timezone.now().isoformat(), 'target_count': len(places),
            'reference_count': records.count(), 'image_count': records.exclude(image_url='').count(),
            'description_count': records.exclude(description='').count(),
            'description_license': 'CC BY-SA 4.0 (첫 문단 발췌, 문서 링크 표시)',
            'license_counts': dict(sorted(Counter(
                records.exclude(image_url='').values_list('image_license_code', flat=True)).items())),
            'fixture_sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
            'excluded': ['raw_response', 'image_bytes', 'AI_EXPORT'],
        }
        output.with_suffix('.manifest.json').write_bytes(
            (json.dumps(summary, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        self.stdout.write(json.dumps(summary, ensure_ascii=False))
