import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from destinations.catalog import catalog_policy, catalog_queryset, public_place
from destinations.models import City, Destination
from destinations.standards import normalize
from integrations.policies import DataUse


class StandardTests(TestCase):
    fixtures = [str(Path(settings.BASE_DIR) / "fixtures/regions.json")]

    def setUp(self):
        self.row = {"시설명": "합성 전시관", "소재지도로명주소": "서울특별시 중구 합성로 1",
                    "위도": "37.5500017", "경도": "126.99"}
        self.city = City.objects.create(country_id="KR", city_key="kr-seoul", name_ko="서울",
                                        timezone="Asia/Seoul")

    def test_source_policy_and_data_validation(self):
        prefix, fields = normalize(self.row, "KR_MUSEUM")
        self.assertEqual(prefix, "서울특별시")
        self.assertEqual(fields.pop("city"), ["KR", "kr-seoul"])
        self.assertEqual(fields["latitude"], "37.550002")
        place = Destination.objects.create(city=self.city, **fields)
        projection = public_place(catalog_queryset().get())
        self.assertIn("15017323", projection["source_url"])
        self.assertEqual(projection["category_code"], "CULTURE")
        self.assertFalse(catalog_policy(place.provider).allows("name", DataUse.AI_EXPORT))
        self.assertFalse(catalog_policy("UNKNOWN").allows("name", DataUse.DISPLAY))
        call_command("check_destination_data", minimum=1, stdout=StringIO())
        Destination.objects.update(external_id="123")
        with self.assertRaises(CommandError):
            call_command("check_destination_data", minimum=1)

    def test_invalid_records(self):
        for change in [{"위도": "NaN"}, {"경도": "37.5"}, {"시설명": "폐관"},
                       {"소재지도로명주소": ""}, {"위도": "0"}]:
            self.assertIsNone(normalize({**self.row, **change}, "KR_MUSEUM"))

    def test_deduplication_and_minimum_protect_previous_file(self):
        with TemporaryDirectory() as folder:
            sites, museums, out = (Path(folder) / name for name in ("a.json", "b.json", "out.json"))
            sites.write_text(json.dumps([dict(self.row, 관광지명="합성 공원")]), encoding="utf8")
            museums.write_text(json.dumps({"records": [self.row] * 500}), encoding="utf8")
            out.write_text("previous", encoding="utf8")
            with self.assertRaisesMessage(CommandError, "합계 1건"):
                call_command("build_standard_fixture", str(sites), str(museums), "--output", str(out))
            self.assertEqual(out.read_text(encoding="utf8"), "previous")
