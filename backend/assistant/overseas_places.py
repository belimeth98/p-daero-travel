"""Request-only Google verification with ID references and display-only confirmation previews.

The stored name is the original user/assistant text, never a copied Google name,
address, coordinate, category, attribution, or raw response.
"""
import os
import re

from rest_framework.exceptions import ValidationError

from integrations.adapters.overseas.places import COUNTRIES, PLACE_POLICY, GooglePlacesAdapter, PlaceQuery
from integrations.policies import DataUse
from integrations.place_previews import preview

from .place_matching import city_aliases, key, same_name

MAX_LOOKUPS = 8


class PlaceResolutionFailure(ValidationError):
    api_error = ('PLACE_RESOLUTION_FAILED', '상담에서 요청한 장소를 확인하지 못했어요.')

    def __init__(self, checks):
        self.status_code = 503 if any(row['status'] == 'unavailable' for row in checks) else 400
        message = ('장소 검색 서비스에 연결하지 못했어요. 잠시 후 다시 검색해 주세요.' if self.status_code == 503 else
                   '상담에서 요청한 장소를 확인하지 못해 초안을 만들지 않았어요. 장소명을 확인해 조건을 다시 입력하거나, 확인하지 못한 추천을 제외해 주세요.')
        super().__init__({'conditions': message, 'place_checks': checks})


def city_matches(city, location):
    if location.country_code != city.country_id:
        return False
    aliases = city_aliases(city)
    if key(location.city_name) in aliases:
        return True
    # Administrative addresses can contain a parent city (Tokyo/Shinjuku).
    # Match complete address tokens, never Rome inside Romeoville.
    tokens = re.findall(r'[^\W_]+', str(location.address or '').casefold())
    for token in tokens:
        if key(token) in aliases:
            return True
        if any(key(token) == alias + key(suffix) for alias in aliases for suffix in ('도', '시', '都', '市')):
            return True
    return False


def query_language(text, country):
    if re.search(r'[가-힣]', text):
        return 'ko'
    if re.search(r'[\u3040-\u30ff\u3400-\u9fff]', text):
        return 'ja' if country == 'JP' else 'zh-TW'
    return 'en'


class OverseasResolver:
    def __init__(self, confirmations=()):
        self.calls = 0
        self.checked = {}
        self.confirmations = {(row['city_id'], key(row['query'])): row['google_place_id'] for row in confirmations}

    def search(self, city, name):
        cache_key = (city.pk, key(name))
        if cache_key in self.checked:
            return self.checked[cache_key]
        if city.country_id not in COUNTRIES:
            return {'status': 'unsupported'}
        if not PLACE_POLICY.allows('external_id', DataUse.PERSIST):
            return {'status': 'unavailable'}
        if self.calls >= MAX_LOOKUPS:
            return {'status': 'limit'}
        self.calls += 1
        language = query_language(name, city.country_id)
        city_name = (city.name_local or city.name_ko) if language != 'ko' else city.name_ko
        confirmed = self.confirmations.get(cache_key)
        lookup = (PlaceQuery(city.country_id, place_id=confirmed, language_code=language) if confirmed else
                  PlaceQuery(city.country_id, text=f'{city_name} {name}'[:200], limit=5, language_code=language))
        result = GooglePlacesAdapter(os.environ.get('GOOGLE_MAPS_SERVER_KEY')).fetch(lookup)
        if not result.ok:
            answer = {'status': 'unavailable'}
        else:
            in_country = [place for place in result.data if place.location.country_code == city.country_id]
            named = [place for place in in_country if same_name(place.location.name, name, city)
                     or (confirmed and place.external_id == confirmed)]
            located = {place.external_id for place in named if city_matches(city, place.location) or
                       (confirmed and place.external_id == confirmed)}
            if len(located) == 1:
                answer = {'status': 'added', 'google_place_id': located.pop()}
                if confirmed:
                    answer['location_confirmed'] = True
            else:
                answer = {'status': 'ambiguous' if len(located) > 1 else 'wrong_city' if named else 'not_found'}
                if not located and len({place.external_id for place in named}) == 1:
                    answer.update(confirmation={'query': name, 'city_id': city.pk,
                        'google_place_id': named[0].external_id, 'city_name': city.name_ko},
                        preview=preview(named[0], 'GOOGLE_PLACES', PLACE_POLICY))
                elif in_country:
                    options = {place.external_id: place for place in (named or in_country)}
                    answer.update(status='ambiguous' if named else 'name_confirmation', options=[{
                        'confirmation': {'query': name, 'city_id': city.pk,
                            'google_place_id': place.external_id, 'city_name': city.name_ko},
                        'preview': preview(place, 'GOOGLE_PLACES', PLACE_POLICY),
                    } for place in list(options.values())[:3]])
        self.checked[cache_key] = answer
        return answer


def verify_references(trip, manual_places):
    external = [place for place in manual_places if place.google_place_id]
    if not external:
        return
    cities = {visit.city_id: visit.city for visit in trip.cities.select_related('city')}
    checks, verified = [], {}
    for place in external:
        identity = (place.city_id, place.google_place_id, place.name)
        if identity in verified:
            continue
        city = cities.get(place.city_id)
        if city is None or city.country_id not in COUNTRIES or not PLACE_POLICY.allows('external_id', DataUse.PERSIST):
            checks.append({'query': place.name, 'status': 'unsupported'})
            continue
        if len(verified) >= MAX_LOOKUPS:
            checks.append({'query': place.name, 'status': 'limit'})
            continue
        result = GooglePlacesAdapter(os.environ.get('GOOGLE_MAPS_SERVER_KEY')).fetch(
            PlaceQuery(city.country_id, place_id=place.google_place_id, language_code=query_language(place.name, city.country_id)))
        status = 'unavailable'
        if result.ok:
            matching = [row for row in result.data if row.external_id == place.google_place_id
                        and row.location.country_code == city.country_id
                        and (same_name(row.location.name, place.name, city) or place.location_confirmed)
                        and (city_matches(city, row.location) or place.location_confirmed)]
            status = 'added' if len(matching) == 1 else 'not_found'
        verified[identity] = status
        if status != 'added':
            checks.append({'query': place.name, 'status': status})
    if checks:
        raise PlaceResolutionFailure(checks)
