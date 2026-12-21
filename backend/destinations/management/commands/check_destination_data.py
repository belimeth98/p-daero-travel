from django.core.management.base import BaseCommand, CommandError
from destinations.catalog import CATEGORIES, catalog_queryset
from destinations.standards import TYPES, fingerprint, local_id


class Command(BaseCommand):
    help = "DB의 유효한 관광지 데이터 수·중복·필수 정보와 모델 검증을 확인합니다."

    def add_arguments(self, parser):
        parser.add_argument("--minimum", type=int, default=500)

    def handle(self, *args, **options):
        seen = set()
        count = 0
        # Restaurants are useful travel data but don't count toward the tourist-place requirement.
        for place in catalog_queryset().filter(city__isnull=False).exclude(category_code="FOOD"):
            if not place.name or not place.address or place.latitude is None or place.longitude is None:
                continue
            if place.provider in TYPES:
                if (place.city.country_id != "KR" or place.category_code != TYPES[place.provider]
                        or place.external_id != local_id(place.name, place.address)):
                    continue
            elif not place.external_id.isdigit() or place.category_code not in CATEGORIES:
                continue
            place.full_clean()
            key = fingerprint(place.name), fingerprint(place.address)
            if key in seen:
                continue
            seen.add(key)
            count += 1
        if count < options["minimum"]:
            raise CommandError(f"유효 관광지 {count}개: 최소 {options['minimum']}개 미달입니다.")
        self.stdout.write(self.style.SUCCESS(f"필수 정보·모델 검증 통과 관광지 {count}개. 실제 출처 증빙은 수집 manifest와 함께 확인하세요."))
