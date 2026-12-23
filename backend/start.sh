#!/bin/sh
set -e
python manage.py migrate --noinput
# Load the bundled catalog only into an empty database, so user data survives redeploys.
if [ "$(python manage.py shell -c 'from destinations.models import Destination; print(int(Destination.objects.exists()))' | tail -1)" = "0" ]; then
  python manage.py loaddata fixtures/regions.json fixtures/kr_destinations.json fixtures/overseas_cities.json fixtures/overseas_destinations.json fixtures/catalog_enrichment.json fixtures/destination_content.json fixtures/overseas_places.json fixtures/domestic_landmarks.json fixtures/must_visit_100.json fixtures/wikimedia_content.json fixtures/community.json
fi
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 1 --threads 8 --timeout 200
