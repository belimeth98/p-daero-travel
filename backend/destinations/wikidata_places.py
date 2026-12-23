"""Overseas sights around each city from Wikidata (CC0): name, position and category only."""
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from destinations.enrichment import CollectionError, NoRedirect, distance_km, wd_user_agent

# P31 values that count as a sight. Restaurants are collected separately from reviewed sources.
CULTURE_TYPES = ('Q33506', 'Q207694', 'Q16735822', 'Q17431399', 'Q588140', 'Q153562', 'Q24354')
ATTRACTION_TYPES = (
    'Q570116', 'Q5393308', 'Q845945', 'Q16970', 'Q2977', 'Q163687', 'Q56242215', 'Q44539',
    'Q22698', 'Q22746', 'Q1107656', 'Q167346', 'Q23413', 'Q92026', 'Q16560', 'Q12518', 'Q1440300',
    'Q12280', 'Q174782', 'Q43501', 'Q2281788', 'Q194195', 'Q40080', 'Q4989906', 'Q5003624',
    'Q483453', 'Q330284', 'Q839954', 'Q11303')
DEFAULT_RADIUS_KM = 15
# Sights of these cities spread further than the default.
RADIUS_KM = {'us-los-angeles': 30, 'sg-singapore': 25, 'au-sydney': 20}
MIN_SITELINKS = 3
# A city radius can cross a border (Johor next to Singapore). Rome also covers the Vatican.
COUNTRY_ITEMS = {'JP': ('Q17',), 'US': ('Q30',), 'AU': ('Q408',), 'IT': ('Q38', 'Q237'), 'CH': ('Q39',),
                 'SG': ('Q334',), 'TW': ('Q865',), 'VN': ('Q881',)}
# Office blocks are skyscrapers too; keep only the widely known ones.
SKYSCRAPER, TOWER, SKYSCRAPER_MIN_SITELINKS = 'Q11303', 'Q12518', 30


def build_query(latitude, longitude, radius_km, country):
    types = ' '.join(f'wd:{qid}' for qid in (*CULTURE_TYPES, *ATTRACTION_TYPES))
    countries = ' '.join(f'wd:{qid}' for qid in COUNTRY_ITEMS[country])
    return f'''SELECT DISTINCT ?item ?type ?coord ?links ?ko ?en WHERE {{
  SERVICE wikibase:around {{
    ?item wdt:P625 ?coord.
    bd:serviceParam wikibase:center "Point({float(longitude)} {float(latitude)})"^^geo:wktLiteral;
      wikibase:radius "{int(radius_km)}".
  }}
  VALUES ?type {{ {types} }}
  ?item wdt:P31 ?type; wikibase:sitelinks ?links.
  VALUES ?country {{ {countries} }}
  ?item wdt:P17 ?country.
  FILTER(?links >= {MIN_SITELINKS})
  FILTER NOT EXISTS {{ ?item wdt:P576 [] }}
  FILTER NOT EXISTS {{ ?item wdt:P3999 [] }}
  OPTIONAL {{ ?item rdfs:label ?ko FILTER(lang(?ko) = "ko") }}
  OPTIONAL {{ ?item rdfs:label ?en FILTER(lang(?en) = "en") }}
}}'''


def sparql(query, attempts=3):
    request = Request('https://query.wikidata.org/sparql?' + urlencode({'query': query, 'format': 'json'}),
                      headers={'User-Agent': wd_user_agent()})
    for attempt in range(1, attempts + 1):
        try:
            with build_opener(NoRedirect()).open(request, timeout=70) as response:
                return json.load(response)['results']['bindings']
        except HTTPError as error:
            status, wait = error.code, error.headers.get('Retry-After', '')
            if status != 429 and status < 500:
                break
        except (URLError, OSError, ValueError, KeyError):
            status, wait = 'network', ''
        if attempt < attempts:
            time.sleep(min(int(wait) if wait.isdigit() else 15 * attempt, 120))
    raise CollectionError(f'Wikidata query failed ({status})')


def select_places(bindings, city, radius_km, limit, seen):
    """Korean-named places first, then the ones with the most language editions."""
    found = {}
    center = (float(city['latitude']), float(city['longitude']))
    for row in bindings:
        qid = row['item']['value'].rsplit('/', 1)[-1]
        point = re.fullmatch(r'Point\((-?[\d.]+) (-?[\d.]+)\)', row['coord']['value'])
        if not re.fullmatch(r'Q\d+', qid) or not point or qid in seen:
            continue
        longitude, latitude = float(point[1]), float(point[2])
        if distance_km(center, (latitude, longitude)) > radius_km:
            continue
        place = found.setdefault(qid, {
            'ko': row.get('ko', {}).get('value', '').strip(), 'en': row.get('en', {}).get('value', '').strip(),
            'links': int(row['links']['value']), 'latitude': latitude, 'longitude': longitude, 'types': set()})
        place['types'].add(row['type']['value'].rsplit('/', 1)[-1])
    named = [(qid, place) for qid, place in found.items() if (place['ko'] or place['en']) and not (
        SKYSCRAPER in place['types'] and place['types'] <= {SKYSCRAPER, TOWER}
        and place['links'] < SKYSCRAPER_MIN_SITELINKS)]
    named.sort(key=lambda item: (not item[1]['ko'], -item[1]['links'], int(item[0][1:])))
    rows = []
    for qid, place in named[:limit]:
        seen.add(qid)
        rows.append({
            'provider': 'WIKIDATA', 'external_id': qid,
            'name': (place['ko'] or place['en'])[:200], 'name_local': place['en'][:200],
            'category_code': 'CULTURE' if place['types'] & set(CULTURE_TYPES) else 'ATTRACTION',
            'latitude': f"{place['latitude']:.6f}", 'longitude': f"{place['longitude']:.6f}",
            'city': [city['country'], city['city_key']]})
    return rows


def collect(cities, limit=30, query=sparql, pause=2, emit=print):
    seen, rows, counts = set(), [], {}
    for index, city in enumerate(cities):
        if index:
            time.sleep(pause)  # One query at a time, well under the service limits.
        key = city['city_key']
        radius = RADIUS_KM.get(key, DEFAULT_RADIUS_KM)
        selected = select_places(query(build_query(city['latitude'], city['longitude'], radius, city['country'])),
                                 city, radius, limit, seen)
        counts[key] = len(selected)
        rows.extend(selected)
        emit(f'{key} radius={radius}km selected={len(selected)}')
    return rows, counts
