"""Verify the enriched offline fixture in isolated SQLite; never modify the development DB."""
import json
import os
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

BASE = Path(__file__).resolve().parent
os.environ.update(DJANGO_SETTINGS_MODULE='config.settings',PYTHON_DOTENV_DISABLED='1')

from django.conf import settings

with TemporaryDirectory(prefix='pdaero-catalog-install-') as folder:
    settings.DATABASES['default']['NAME']=str(Path(folder)/'install.sqlite3')
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import connection
    from destinations.models import City, Destination, DestinationContent

    expected=json.loads((BASE/'fixtures/catalog_enrichment.manifest.json').read_text(encoding='utf-8'))
    sink=StringIO()
    call_command('migrate',interactive=False,stdout=sink,verbosity=0)
    call_command('loaddata',*[str(BASE/'fixtures'/name) for name in
        ('regions.json','kr_destinations.json','overseas_cities.json','overseas_destinations.json')],stdout=sink,verbosity=0)
    for _ in range(2):
        call_command('loaddata',str(BASE/'fixtures/catalog_enrichment.json'),stdout=sink,verbosity=0)
        content_path=BASE/'fixtures/destination_content.json'
        if content_path.exists():
            call_command('loaddata',str(content_path),stdout=sink,verbosity=0)
            content_expected=json.loads(content_path.with_suffix('.manifest.json').read_text(encoding='utf-8'))
            assert DestinationContent.objects.count()==content_expected['reference_count']
            assert DestinationContent.objects.exclude(image_url='').count()==content_expected['image_count']
            assert DestinationContent.objects.exclude(description='').count()==content_expected['description_count']
        assert Destination.objects.count()==expected['database_total']
        for category,count in expected['database_category_counts'].items():
            assert Destination.objects.filter(category_code=category).count()==count
        assert City.objects.filter(country_id='KR').count()==expected['domestic_city_count']
        with connection.cursor() as cursor:
            assert not cursor.execute('PRAGMA foreign_key_check').fetchall()
    # Overseas sights added after the enrichment snapshot; loading twice must not duplicate them.
    for _ in range(2):
        call_command('loaddata',str(BASE/'fixtures/overseas_places.json'),stdout=sink,verbosity=0)
        assert Destination.objects.count()==expected['database_total']+366
        with connection.cursor() as cursor:
            assert not cursor.execute('PRAGMA foreign_key_check').fetchall()
    # Well-known domestic sights the per-city cap had left out.
    for _ in range(2):
        call_command('loaddata',str(BASE/'fixtures/domestic_landmarks.json'),stdout=sink,verbosity=0)
        assert Destination.objects.count()==expected['database_total']+366+570
        assert Destination.objects.filter(city__city_key='kr-seoul',name='경복궁').exists()
        with connection.cursor() as cursor:
            assert not cursor.execute('PRAGMA foreign_key_check').fetchall()
    # Wikipedia intros and Commons photos attach to the places loaded above.
    wiki_path=BASE/'fixtures/wikimedia_content.json'
    wiki_expected=json.loads(wiki_path.with_suffix('.manifest.json').read_text(encoding='utf-8'))
    for _ in range(2):
        call_command('loaddata',str(wiki_path),stdout=sink,verbosity=0)
        rows=DestinationContent.objects.filter(provider='WIKIMEDIA')
        assert rows.count()==wiki_expected['reference_count']
        for row in rows.select_related('destination'):
            row.full_clean(validate_unique=False,validate_constraints=False)
        with connection.cursor() as cursor:
            assert not cursor.execute('PRAGMA foreign_key_check').fetchall()
    print(f"Offline catalog verified: {Destination.objects.count()} places, {City.objects.count()} cities; loaded twice.")
    connection.close()
