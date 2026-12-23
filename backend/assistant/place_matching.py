"""Local name matching without choosing the first ambiguous substring."""
import re
import unicodedata
from collections import defaultdict
from functools import lru_cache

# Matching one name against the whole catalog repeats the same pure string work for every row.
CACHE_SIZE = 65536


def key(value):
    return _key(str(value or ''))


@lru_cache(maxsize=CACHE_SIZE)
def _key(value):
    text = unicodedata.normalize('NFKD', value).casefold()
    return ''.join(char for char in text if char.isalnum() and not unicodedata.combining(char))


def city_aliases(city):
    return _city_aliases(city.country_id, city.city_key, city.name_ko, city.name_local)


@lru_cache(maxsize=CACHE_SIZE)
def _city_aliases(country_id, city_key, name_ko, name_local):
    slug = re.sub(r'^' + re.escape(country_id) + r'[-_:]', '', city_key, flags=re.IGNORECASE)
    values = [name_ko, name_local, re.sub(r'[-_]+', ' ', slug), name_ko.split()[-1]]
    aliases = set()
    for value in values:
        if not value:
            continue
        aliases.add(key(value))
        aliases.add(key(re.sub(r'(?:특별자치시|특별시|광역시|시|군|구)$', '', value)))
    return frozenset(value for value in aliases if len(value) >= 2)


def same_name(name, query, city):
    left, right = key(name), key(query)
    if not left or not right:
        return False
    return left == right or any(left == alias + right or alias + left == right for alias in city_aliases(city))


def distinct_places(places, taken=()):
    """Drop another catalog row of a sight: same city, address and name (city prefix aside).

    Catalog sources can list one sight twice. Rows without an address are kept.
    """
    seen = defaultdict(list)
    for place in taken:
        seen[place.city_id, key(place.address)].append(place)
    result = []
    for place in places:
        address = key(place.address)
        if address:
            rows = seen[place.city_id, address]
            if any(same_name(place.name, other.name, place.city) for other in rows):
                continue
            rows.append(place)
        result.append(place)
    return result


def place_elsewhere(rows, query, city_ids):
    """The one sight of this exact name, when it stands in a city outside the trip; otherwise None."""
    def named(place):
        for name in (place.name, place.name_local):
            name = re.sub(r'\[[^\]]*\]|\([^)]*\)', '', name or '')
            if same_name(name, query, place.city) or (key(query).endswith('성') and same_name(name, f'{query}공원', place.city)):
                return True
        return False

    matches = [place for place in rows if place.category_code != 'FOOD' and named(place)]
    # A name shared by several cities is too generic to say where the traveller meant.
    if len({place.city_id for place in matches}) != 1 or matches[0].city_id in city_ids:
        return None
    return matches[0]


def find_catalog_place(rows, query, *, retained=None, partial=False):
    places = list(rows)
    if retained is not None:
        previous = next((place for place in places if place.pk == retained), None)
        if previous is not None:
            return previous
    exact = [place for place in places if any(same_name(name, query, place.city)
             for name in (place.name, place.name_local) if name)]
    exact = distinct_places(exact)
    if exact:
        identities = {(place.city_id, key(place.name)) for place in exact}
        if len(identities) == 1:
            return next((place for place in exact if place.pk == retained), exact[0])
        return None
    if partial and len(str(query).strip()) >= 2:
        matches = [place for place in places if any(key(query) in key(name)
                   for name in (place.name, place.name_local) if name)]
        if len({(place.city_id, key(place.name)) for place in matches}) == 1 and matches:
            return next((place for place in matches if place.pk == retained), matches[0])
    return None
