"""Local name matching without choosing the first ambiguous substring."""
import re
import unicodedata


def key(value):
    text = unicodedata.normalize('NFKD', str(value or '')).casefold()
    return ''.join(char for char in text if char.isalnum() and not unicodedata.combining(char))


def city_aliases(city):
    slug = re.sub(r'^' + re.escape(city.country_id) + r'[-_:]', '', city.city_key, flags=re.IGNORECASE)
    values = [city.name_ko, city.name_local, re.sub(r'[-_]+', ' ', slug), city.name_ko.split()[-1]]
    aliases = set()
    for value in values:
        if not value:
            continue
        aliases.add(key(value))
        aliases.add(key(re.sub(r'(?:특별자치시|특별시|광역시|시|군|구)$', '', value)))
    return {value for value in aliases if len(value) >= 2}


def same_name(name, query, city):
    left, right = key(name), key(query)
    if not left or not right:
        return False
    return left == right or any(left == alias + right or alias + left == right for alias in city_aliases(city))


def find_catalog_place(rows, query, *, retained=None, partial=False):
    places = list(rows)
    if retained is not None:
        previous = next((place for place in places if place.pk == retained), None)
        if previous is not None:
            return previous
    exact = [place for place in places if any(same_name(name, query, place.city)
             for name in (place.name, place.name_local) if name)]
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
