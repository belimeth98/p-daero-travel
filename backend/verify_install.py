"""Rehearse the documented installation without opening the developer's SQLite file."""
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import django
from django.conf import settings
from django.core.management import call_command
from django.db import connections

FIXTURES = Path(__file__).resolve().parent / "fixtures"
CATALOG = ("regions", "kr_destinations", "overseas_cities", "overseas_destinations")


def check(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


def inspect_data(manifest):
    from django.contrib.auth import get_user_model
    from community.models import Comment, Post
    from destinations.catalog import catalog_queryset
    from destinations.models import City, Country, Currency, Destination

    connections["default"].check_constraints()
    check("currencies", Currency.objects.filter(is_active=True).count(), 9)
    check("countries", Country.objects.filter(is_enabled=True).count(), 9)
    cities = City.objects.filter(is_enabled=True, country__is_enabled=True)
    check("KR cities", cities.filter(country_id="KR").count(), manifest["city_count"])
    check("other cities", cities.exclude(country_id="KR").count(), 14)
    places = catalog_queryset()
    check("KR places", places.filter(city__country_id="KR").count(), manifest["destination_count"])
    check("sources", Counter(places.values_list("provider", flat=True)), {**manifest["counts"], "WIKIDATA": 17})
    check("catalog coverage", places.count(), Destination.objects.count())
    for place in places.filter(provider="WIKIDATA"):
        place.full_clean()
        if (not place.city_id or place.city.country_id == "KR" or place.latitude is None
                or place.longitude is None or not place.external_id.startswith("Q")
                or not place.external_id[1:].isdigit()):
            raise ValueError(f"Invalid overseas destination {place.pk}")
    users = get_user_model().objects.all()
    check("sample users", set(users.values_list("username", flat=True)), {"pdaero_demo_1", "pdaero_demo_2"})
    check("usable sample passwords", any(u.has_usable_password() for u in users), False)
    check("public posts", Post.objects.filter(visibility="PUBLIC").count(), 3)
    check("comments", Comment.objects.count(), 3)
    authors = set(users.values_list("pk", flat=True))
    check("post authors", set(Post.objects.values_list("author_id", flat=True)), authors)
    check("comment authors", set(Comment.objects.values_list("author_id", flat=True)), authors)
    check("commented posts", Comment.objects.order_by().values("post_id").distinct().count(), 3)
    return (
        set(cities.values_list("pk", "country_id", "city_key")),
        set(places.values_list("pk", "provider", "external_id", "city_id")),
    )


def main():
    os.environ.update(DJANGO_SETTINGS_MODULE="config.settings", DJANGO_DEBUG="1",
                      PYTHON_DOTENV_DISABLED="1", GOOGLE_MAPS_SERVER_KEY="", GMS_API_KEY="")
    manifest = json.loads((FIXTURES / "kr_destinations.manifest.json").read_text(encoding="utf-8"))
    check("KR fixture SHA-256", hashlib.sha256((FIXTURES / "kr_destinations.json").read_bytes()).hexdigest(),
          manifest["sha256"])
    with TemporaryDirectory(prefix="pdaero-") as folder:
        settings.DATABASES["default"]["NAME"] = Path(folder) / "verify.sqlite3"
        settings.MEDIA_ROOT = Path(folder) / "media"
        django.setup()
        try:
            call_command("migrate", interactive=False, verbosity=0)
            for attempt in range(2):
                call_command("loaddata", *(str(FIXTURES / f"{name}.json") for name in CATALOG), verbosity=0)
                call_command("loaddata", str(FIXTURES / "community.json"), verbosity=0)
                current = inspect_data(manifest)
                if attempt == 0:
                    original = current
                elif current != original:
                    raise ValueError("Reload changed city or destination identities")
            call_command("check_destination_data", minimum=500)
            print(f"OK: migrations, SHA-256, {len(current[0])} cities, {len(current[1])} destinations, "
                  "sample community, stable reload")
        finally:
            connections.close_all()


if __name__ == "__main__":
    main()
