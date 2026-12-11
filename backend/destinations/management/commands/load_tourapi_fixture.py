import json
from pathlib import Path

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
from django.core.serializers.base import DeserializationError
from django.db import IntegrityError, transaction

from destinations.models import City, Country
from destinations.tourapi import REGIONS


class Command(BaseCommand):
    help = "수집한 TourAPI 관광지를 불러오고, 참조 도시가 없을 때만 생성합니다."

    def add_arguments(self, parser):
        parser.add_argument("fixture", type=Path)

    def handle(self, *args, **options):
        try:
            rows = json.loads(options["fixture"].read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            raise CommandError("TourAPI fixture 파일을 읽을 수 없습니다.") from None

        regions = {city_key: name for city_key, name in REGIONS.values()}
        destinations = []
        city_keys = set()
        try:
            if not isinstance(rows, list):
                raise ValueError
            for row in rows:
                if row["model"] == "destinations.city":
                    # Older collector fixtures also carried city rows.
                    continue
                fields = row["fields"]
                country_code, city_key = fields["city"]
                if (row["model"] != "destinations.destination" or fields["provider"] != "TOURAPI"
                        or country_code != "KR" or city_key not in regions):
                    raise ValueError
                destinations.append(row)
                city_keys.add(city_key)
        except (KeyError, TypeError, ValueError):
            raise CommandError("TourAPI fixture의 모델 또는 도시 참조가 올바르지 않습니다.") from None

        if not destinations:
            raise CommandError("TourAPI fixture에 불러올 관광지가 없습니다.")

        try:
            with transaction.atomic():
                if not Country.objects.filter(pk="KR").exists():
                    raise CommandError("먼저 fixtures/regions.json을 불러와 주세요.")
                for city_key in sorted(city_keys):
                    city_name = regions[city_key]
                    City.objects.get_or_create(
                        country_id="KR",
                        city_key=city_key,
                        defaults={"name_ko": city_name, "admin_area": city_name, "timezone": "Asia/Seoul"},
                    )
                for destination in serializers.deserialize("python", destinations):
                    destination.save()
        except (DeserializationError, IntegrityError):
            raise CommandError("TourAPI fixture의 관광지 데이터를 저장할 수 없습니다.") from None

        self.stdout.write(self.style.SUCCESS(f"TourAPI 관광지 {len(destinations)}개를 불러왔습니다."))
