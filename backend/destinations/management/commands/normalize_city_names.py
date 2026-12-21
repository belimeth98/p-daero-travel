from django.core.management.base import BaseCommand
from django.db import transaction

from destinations.city_names import canonical_city_name
from destinations.models import City


class Command(BaseCommand):
    help = "국내 도시 이름을 전체 행정구역 표기로 통일합니다. 기본은 미리보기입니다."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="도시 ID와 연결을 유지하며 이름만 반영")

    def handle(self, *args, **options):
        changes = []
        with transaction.atomic():
            cities = City.objects.filter(country_id="KR").order_by("pk")
            if options["apply"]:
                cities = cities.select_for_update()
            for city in cities:
                name = canonical_city_name(city.country_id, city.city_key, city.name_ko, city.admin_area)
                if name and name != city.name_ko:
                    changes.append((city.name_ko, name))
                    if options["apply"]:
                        city.name_ko = name
                        city.save(update_fields=["name_ko", "updated_at"])
        for previous, name in changes:
            self.stdout.write(f"{previous} → {name}")
        self.stdout.write(f"{'반영' if options['apply'] else '미리보기'}: {len(changes)}개 도시 이름")
