"""Resumeable, bounded enrichment. Keys/raw responses/media files are never exported."""
import hashlib
import json
import os
from collections import Counter, defaultdict, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError

from destinations.catalog import catalog_queryset
from destinations.content import CONTENT_FIELDS, CONTENT_POLICY, SOURCE_URL, normalize_content
from destinations.enrichment import CollectionError, distance_km, normalize_domestic, tour_request
from destinations.models import DestinationContent
from destinations.standards import fingerprint
from destinations.tourapi import CollectionLimitError
from integrations.policies import DataUse


def save_content(place_id, values):
    if not all(CONTENT_POLICY.allows(key, DataUse.PERSIST) for key in values
               if key not in ('provider', 'source_external_id')):
        raise ValueError('Unsupported content field')
    record = DestinationContent.objects.filter(destination_id=place_id).first()
    if record is None:
        record = DestinationContent(destination_id=place_id)
    elif record.source_external_id != values['source_external_id']:
        record.description = ''
        record.description_source_url = ''
        record.description_checked_at = None
    for key, value in values.items():
        setattr(record, key, value)
    record.full_clean()
    record.save()


def discover_images(key, targets, emit):
    by_id = {p.external_id: p for p in targets if p.provider == 'TOURAPI'}
    by_name = defaultdict(list)
    for place in targets:
        if place.provider != 'TOURAPI':
            by_name[(place.city.city_key, fingerprint(place.name))].append(place)
    seen = set()
    for kind in ('12', '28', '14'):
        page = 1
        while True:
            rows, total = tour_request(key, 'areaBasedList2', contentTypeId=kind, pageNo=page)
            stamp = timezone.now()
            with transaction.atomic():
                for row in rows:
                    identifier = str(row.get('contentid', ''))
                    place = by_id.get(identifier)
                    if place is None:
                        core = normalize_domestic(row)
                        if core:
                            matches = [p for p in by_name[(core['city'][1], fingerprint(core['name']))]
                                if p.latitude is not None and p.longitude is not None
                                and distance_km((float(p.latitude), float(p.longitude)),
                                                (float(core['latitude']), float(core['longitude']))) <= .4]
                            if len(matches) == 1:
                                place = matches[0]
                    if place is None or place.pk in seen:
                        continue
                    try:
                        values = normalize_content(row, identifier, stamp, include_description=False)
                        save_content(place.pk, values)
                        seen.add(place.pk)
                    except (ValueError, TypeError, ValidationError):
                        continue
            emit(f'전국 사진 참조: 유형 {kind}, 페이지 {page}, 연결 {len(seen)}곳')
            if not rows or page * 1000 >= total:
                break
            page += 1
            if page > 100:
                raise CollectionError('TourAPI pagination safety limit reached')
    return len(seen)


def balanced_targets(targets, limit, refresh):
    groups = defaultdict(deque)
    for place in targets:
        try:
            content = place.content
        except DestinationContent.DoesNotExist:
            content = None
        if content and content.description_checked_at and not refresh:
            continue
        identifier = content.source_external_id if content else (place.external_id if place.provider == 'TOURAPI' else '')
        if identifier.isdigit():
            groups[(place.city_id, place.category_code)].append((place.pk, identifier))
    result = []
    while len(result) < limit and any(groups.values()):
        for group in groups.values():
            if group and len(result) < limit:
                result.append(group.popleft())
    return result


def fetch_content(key, identifier):
    rows, _ = tour_request(key, 'detailCommon2', contentId=identifier, numOfRows=1)
    if len(rows) != 1:
        raise CollectionError('TourAPI common details missing or ambiguous')
    return normalize_content(rows[0], identifier, timezone.now())


class Command(BaseCommand):
    help = '국내 관광지 사진·소개문을 원본 ID를 유지하며 수집합니다. 이용조건이 없는 사진은 저장하지 않습니다.'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=30)
        parser.add_argument('--city', action='append')
        parser.add_argument('--national', action='store_true')
        parser.add_argument('--refresh', action='store_true')
        parser.add_argument('--workers', type=int, default=2)
        parser.add_argument('--export', type=Path, default=Path('fixtures/destination_content.json'))

    def handle(self, *args, **options):
        key = os.environ.get('DATA_GO_KR_KEY', '').strip()
        if not key:
            raise CommandError('backend/.env에 DATA_GO_KR_KEY를 설정하세요.')
        if not 0 <= options['limit'] <= 6000 or not 1 <= options['workers'] <= 4:
            raise CommandError('조회 상한은 0~6000건, 동시 요청은 1~4개를 사용하세요.')
        queryset = catalog_queryset().filter(city__country_id='KR').exclude(category_code='FOOD')
        if options['city']:
            queryset = queryset.filter(city__city_key__in=options['city'])
        targets = list(queryset.order_by('pk'))
        failures = 0
        quota_exhausted = False
        if options['national']:
            try:
                discover_images(key, targets, self.stdout.write)
            except CollectionLimitError:
                self.stderr.write('TourAPI 호출 한도에 도달했습니다. 확인된 진행 상태를 저장합니다.')
                quota_exhausted = True
                failures += 1
            except CollectionError as exc:
                self.stderr.write(str(exc))
                failures += 1
            # Re-read the newly saved content references, without changing destination identities.
            targets = list(queryset.order_by('pk'))
        jobs = iter([] if quota_exhausted else balanced_targets(targets, options['limit'], options['refresh']))
        succeeded = 0
        consecutive_errors = 0
        stopped = False
        with ThreadPoolExecutor(max_workers=options['workers']) as executor:
            pending = {}
            def enqueue():
                job = next(jobs, None)
                if job:
                    place_id, identifier = job
                    pending[executor.submit(fetch_content, key, identifier)] = place_id
            for _ in range(options['workers']):
                enqueue()
            while pending:
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    place_id = pending.pop(future)
                    try:
                        save_content(place_id, future.result())
                        succeeded += 1
                        consecutive_errors = 0
                    except CollectionLimitError:
                        quota_exhausted = True
                        stopped = True
                        failures += 1
                        self.stderr.write('TourAPI 호출 한도에 도달했습니다. 추가 요청을 중단하고 진행 상태를 저장합니다.')
                    except (CollectionError, ValueError, TypeError, ValidationError) as exc:
                        failures += 1
                        consecutive_errors += 1
                        # Exception type only: no URLs, keys or unreviewed response text in logs.
                        self.stderr.write(f'콘텐츠 조회 실패: {type(exc).__name__}')
                    if consecutive_errors >= 5:
                        stopped = True
                    if not stopped:
                        enqueue()
                if succeeded and succeeded % 25 == 0:
                    self.stdout.write(f'소개문 상세 조회 {succeeded}곳 완료')
                if stopped:
                    for future in pending:
                        future.cancel()
                    break
        records = DestinationContent.objects.filter(
            provider='TOURAPI', destination__is_active=True).select_related('destination')
        output = options['export']
        output.parent.mkdir(parents=True, exist_ok=True)
        serialized = serializers.serialize('json', records.order_by('destination_id'),
            use_natural_foreign_keys=True, use_natural_primary_keys=True, ensure_ascii=False, indent=2)
        temporary_output = output.with_suffix(output.suffix + '.tmp')
        temporary_output.write_text(serialized + '\n', encoding='utf-8')
        os.replace(temporary_output, output)
        summary = {
            'source': SOURCE_URL, 'collected_at': timezone.now().isoformat(),
            'reference_count': records.count(), 'image_count': records.exclude(image_url='').count(),
            'description_count': records.exclude(description='').count(), 'this_run_succeeded': succeeded,
            'this_run_failures': failures, 'stopped_after_errors': stopped,
            'quota_exhausted': quota_exhausted,
            'pending_linked_descriptions': records.filter(description_checked_at__isnull=True).count(),
            'license_counts': dict(Counter(records.exclude(image_url='').values_list('image_license_code', flat=True))),
            'fixture_sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
            'display_rule': 'Type3 images use contain; no crop, filters, text overlay or derivative image files.',
            'excluded': ['raw_response', 'image_bytes', 'api_key', 'AI_EXPORT'],
        }
        output.with_suffix('.manifest.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        self.stdout.write(json.dumps(summary, ensure_ascii=False))
        if quota_exhausted:
            raise CommandError('호출 한도 복구 후 --national 없이 다시 실행하면 완료한 소개문을 건너뛰고 이어받습니다.')
