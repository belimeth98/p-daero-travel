import hashlib
import json
import os
import tempfile
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from destinations.models import Destination
from destinations.tourapi import CONTENT_TYPES, REGIONS, CollectionError, fetch_page, normalize_place


class Command(BaseCommand):
    help = "TourAPI 허용 관광지 필드만 수집해 자연키 기반 fixture와 출처 기록을 생성합니다. DB는 변경하지 않습니다."

    def add_arguments(self, parser):
        parser.add_argument("--output", default="fixtures/tourapi_destinations.json")
        parser.add_argument("--minimum", type=int, default=500)
        parser.add_argument("--limit", type=int, default=600)
        parser.add_argument("--region", action="append", choices=list(REGIONS))

    def handle(self, *args, **options):
        key = os.environ.get("DATA_GO_KR_KEY", "").strip()
        if not key:
            raise CommandError("backend/.env의 DATA_GO_KR_KEY를 설정해 주세요. 키 값은 로그나 채팅에 남기지 마세요.")
        minimum, limit = options["minimum"], options["limit"]
        if not 1 <= minimum <= limit <= 10000:
            raise CommandError("1 <= minimum <= limit <= 10000이어야 합니다.")
        stamp = timezone.now().isoformat()
        places, cities, seen_ids, seen_places = [], {}, set(), set()
        skipped = 0
        try:
            # Round-robin by category and region avoids collecting only one city's first page.
            exhausted = set()
            regions = list(dict.fromkeys(options["region"] or REGIONS))
            for page in range(1, 21):
                for region in regions:
                    city_key, city_name = REGIONS[region]
                    for kind in CONTENT_TYPES:
                        if (region, kind) in exhausted or len(places) >= limit:
                            continue
                        rows, total = fetch_page(key, region, kind, page)
                        if not rows or page * 100 >= total:
                            exhausted.add((region, kind))
                        for row in rows:
                            values = normalize_place(row, kind)
                            if values is None:
                                skipped += 1
                                continue
                            fingerprint = (" ".join(values["name"].split()).casefold(),
                                           " ".join(values["address"].split()).casefold())
                            if values["external_id"] in seen_ids or fingerprint in seen_places:
                                skipped += 1
                                continue
                            destination = Destination(provider="TOURAPI", **values)
                            destination.full_clean(exclude=["city"], validate_unique=False, validate_constraints=False)
                            seen_ids.add(values["external_id"])
                            seen_places.add(fingerprint)
                            cities[city_key] = {"model": "destinations.city", "fields": {
                                "country": "KR", "city_key": city_key, "name_ko": city_name,
                                "name_local": None, "admin_area": city_name, "timezone": "Asia/Seoul",
                                "latitude": None, "longitude": None, "is_enabled": True,
                                "created_at": stamp, "updated_at": stamp}}
                            places.append({"model": "destinations.destination", "fields": {
                                "provider": "TOURAPI", **values, "city": ["KR", city_key],
                                "name_local": None, "fetched_at": stamp, "expires_at": None,
                                "is_active": True, "created_at": stamp, "updated_at": stamp}})
                            if len(places) >= limit:
                                break
                if len(places) >= limit or len(exhausted) == len(regions) * len(CONTENT_TYPES):
                    break
        except CollectionError as exc:
            raise CommandError(str(exc)) from None
        if len(places) < minimum:
            raise CommandError(f"중복·누락 제외 {len(places)}개로 최소 {minimum}개 미달입니다. 기존 fixture를 유지합니다.")
        output = Path(options["output"])
        output.parent.mkdir(parents=True, exist_ok=True)
        encoded = (json.dumps([*cities.values(), *places], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        manifest = {"provider": "TOURAPI", "source": "https://www.data.go.kr/data/15101578/openapi.do",
                    "collected_at": stamp, "destination_count": len(places), "city_count": len(cities),
                    "skipped_or_duplicate_count": skipped, "sha256": hashlib.sha256(encoded).hexdigest(),
                    "excluded_fields": ["images", "overview", "opening_hours", "raw_response"],
                    "categories": CONTENT_TYPES, "real_api_collection": True}
        for target, data in ((output, encoded), (output.with_suffix(".manifest.json"),
                            (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))):
            temp_name = None
            try:
                with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
                    temp_name = temp.name
                    temp.write(data)
                os.replace(temp_name, target)
            finally:
                if temp_name and os.path.exists(temp_name):
                    os.unlink(temp_name)
        self.stdout.write(self.style.SUCCESS(f"관광지 {len(places)}개·도시 {len(cities)}개 fixture 생성 완료. DB 로드는 별도입니다."))
