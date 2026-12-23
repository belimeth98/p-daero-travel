"""Live lookup for places outside the catalog. Only the provider's place ID (and Kakao's place URL) is kept."""
import os
import re

from rest_framework import serializers

from integrations.adapters.domestic.kakao_local import KAKAO_LOCAL_POLICY, KakaoLocalAdapter, LocalSearchQuery
from integrations.adapters.overseas.places import COUNTRIES, PLACE_POLICY, GooglePlacesAdapter, PlaceQuery
from integrations.place_previews import preview, search_error
from integrations.policies import DataUse


def kakao_reference(place_id):
    """Fields to store for a Kakao place; empty when the ID is not one or policy forbids keeping it."""
    if not (re.fullmatch(r"\d{1,32}", place_id or "") and KAKAO_LOCAL_POLICY.allows("external_id", DataUse.PERSIST)
            and KAKAO_LOCAL_POLICY.allows("map_url", DataUse.PERSIST)):
        return {}
    # Kakao's place_url is this address for the ID, so it needs no separate copy of the response.
    return {"kakao_place_id": place_id, "kakao_place_url": f"https://place.map.kakao.com/{place_id}"}


def lookup_city(trip, city_id):
    visit = trip.cities.select_related("city").filter(city_id=city_id).first()
    city = visit.city if visit else trip.departure_city if trip.departure_city_id == city_id else None
    if city is None or not city.is_enabled or (city.country_id != "KR" and city.country_id not in COUNTRIES):
        raise serializers.ValidationError({"city_id": "장소를 검색할 수 있는 여행 도시를 선택해 주세요."})
    return city


def search(city, query):
    """Returns (provider, result). Nothing from the result is stored here."""
    text = f"{city.name_ko} {query}"[:200]
    if city.country_id == "KR":
        adapter = KakaoLocalAdapter(os.environ.get("KAKAO_REST_API_KEY"))
        return "KAKAO_LOCAL", adapter.fetch(LocalSearchQuery(text, size=10))
    adapter = GooglePlacesAdapter(os.environ.get("GOOGLE_MAPS_SERVER_KEY"))
    return "GOOGLE_PLACES", adapter.fetch(PlaceQuery(city.country_id, text=text, limit=10))


def failure(provider, result):
    if result.ok:
        return None
    code = result.error.code
    status = {"AUTH_ERROR": 503, "RATE_LIMITED": 429, "UPSTREAM_TIMEOUT": 504}.get(code, 502)
    label = "카카오" if provider == "KAKAO_LOCAL" else "Google Maps"
    return search_error(provider, status, code, f"{label} 장소 검색을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")


def projections(provider, result):
    policy = KAKAO_LOCAL_POLICY if provider == "KAKAO_LOCAL" else PLACE_POLICY
    rows = []
    for place in result.data:
        shown = preview(place, provider, policy)
        link = kakao_reference(place.external_id).get("kakao_place_url") if provider == "KAKAO_LOCAL" else None
        rows.append({"id": place.external_id, "name": shown.get("name"), "address": shown.get("address"),
                     "map_url": link or shown.get("map_url"), "attributions": shown.get("attributions", [])})
    return rows


def resolve(city, place_id, query):
    """Confirm a picked ID with the provider. Returns (fields to store, error response)."""
    if city.country_id == "KR":
        # Kakao has no lookup by ID, so the same search is run again.
        provider, result = search(city, query)
    else:
        provider = "GOOGLE_PLACES"
        adapter = GooglePlacesAdapter(os.environ.get("GOOGLE_MAPS_SERVER_KEY"))
        result = adapter.fetch(PlaceQuery(city.country_id, place_id=place_id))
    failed = failure(provider, result)
    if failed is not None:
        return None, failed
    found = any(place.external_id == place_id for place in result.data)
    if provider == "KAKAO_LOCAL":
        fields = kakao_reference(place_id) if found else {}
    else:
        fields = {"google_place_id": place_id} if found and PLACE_POLICY.allows("external_id", DataUse.PERSIST) else {}
    if not fields:
        raise serializers.ValidationError({"external_place": "선택한 장소를 확인하지 못했어요. 다시 검색해 주세요."})
    return {"google_place_id": None, "kakao_place_id": None, "kakao_place_url": None, **fields}, None
