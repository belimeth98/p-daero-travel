"""Build an offline fixture from public standard data JSON downloads without storing raw rows."""
import hashlib
import json
from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from destinations.catalog import SOURCES, catalog_policy
from destinations.models import Destination
from destinations.standards import CITIES, fingerprint, normalize
from integrations.policies import DataUse


def read_rows(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise CommandError(f"표준데이터 JSON 확인 필요: {path.name}") from exc
    rows = data.get("records") if isinstance(data, dict) else data
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        raise CommandError("표준데이터의 records 배열을 확인하세요.")
    return rows


class Command(BaseCommand):
    help = "전국 관광지 및 박물관·미술관 표준데이터로 국내 도시·관광지 fixture를 만듭니다."

    def add_arguments(self, parser):
        parser.add_argument("sites", type=Path)
        parser.add_argument("museums", type=Path)
        parser.add_argument("--output", default=Path("fixtures/kr_destinations.json"), type=Path)

    def handle(self, *args, **options):
        sources, cities, places, candidates = {}, {}, [], []
        stamp = timezone.now().isoformat()
        for provider, path in (("KR_TOURIST_SITE", options["sites"]), ("KR_MUSEUM", options["museums"])):
            rows = read_rows(path)
            label, url = SOURCES[provider]
            sources[provider] = {"title": label, "source": url, "rows": len(rows)}
            for row in rows:
                item = normalize(row, provider)
                if item:
                    date = str(row.get("REFERENCE_DATE") or row.get("데이터기준일자") or "")
                    candidates.append((date, *item))

        # Prefer the newest record even when two different datasets describe the same place.
        names, addresses, points = set(), set(), set()
        for _, prefix, fields in sorted(candidates, key=lambda item: item[0], reverse=True):
            name, address = fingerprint(fields["name"]), fingerprint(fields["address"])
            point = fields["latitude"], fields["longitude"]
            if name in names or address in addresses or point in points:
                continue
            policy = catalog_policy(fields["provider"])
            if not all(policy.allows(k, DataUse.PERSIST) for k in fields if k != "provider"):
                raise CommandError("허용되지 않은 저장 필드입니다.")
            obj = Destination(**{k: v for k, v in fields.items() if k != "city"})
            obj.full_clean(exclude=["city"], validate_unique=False, validate_constraints=False)
            names.add(name)
            addresses.add(address)
            points.add(point)
            city_key = fields["city"][1]
            city_name = prefix.split()[-1][:-1] if " " in prefix else prefix[:2]
            cities[city_key] = {"model": "destinations.city", "fields": {
                "country": "KR", "city_key": city_key, "name_ko": city_name,
                "admin_area": prefix.split()[0], "timezone": "Asia/Seoul",
                "created_at": stamp, "updated_at": stamp}}
            places.append({"model": "destinations.destination", "fields": {
                **fields, "fetched_at": stamp, "created_at": stamp, "updated_at": stamp}})
        counts = Counter(p["fields"]["provider"] for p in places)
        if len(places) < 500 or set(counts) != set(sources):
            raise CommandError(f"두 출처 합계 {len(places)}건. 출처와 최소 500건 기준을 확인하세요.")
        fixture = [cities[k] for k in sorted(cities)] + sorted(places, key=lambda p: p["fields"]["external_id"])
        data = ("[\n" + ",\n".join(json.dumps(row, ensure_ascii=False) for row in fixture) + "\n]\n").encode()
        manifest = {"sources": sources, "generated_at": stamp, "destination_count": len(places),
                    "city_count": len(cities), "counts": counts, "duplicates_removed": len(candidates) - len(places),
                    "outside_scope_or_invalid": sum(s["rows"] for s in sources.values()) - len(candidates),
                    "city_scope": list(CITIES), "sha256": hashlib.sha256(data).hexdigest(),
                    "external_id": "SHA-256(normalized name|address)[:24]", "tourapi": False}
        path = options["output"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.with_suffix(".manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        self.stdout.write(f"{len(places)} places, {len(cities)} cities, {counts}")
