"""Resolve saved domestic itinerary names for a request-only Kakao map display."""
import os
import re

from django.shortcuts import get_object_or_404
from rest_framework.response import Response

from assistant.chat import redact_private_text
from destinations.catalog import catalog_queryset, public_place
from destinations.standards import fingerprint
from integrations.adapters.domestic.kakao_local import KAKAO_LOCAL_POLICY, KakaoLocalAdapter, LocalSearchQuery
from integrations.place_previews import search_error
from integrations.policies import DataUse

from .external_places import PrivateExternalPlaceView
from .versioning import PlanConflict


def name_key(text):
    return fingerprint(text).replace("해수욕장", "해변")


def region_tokens(text):
    aliases = {
        "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구",
        "인천광역시": "인천", "광주광역시": "광주", "대전광역시": "대전",
        "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기",
        "강원특별자치도": "강원", "강원도": "강원", "충청북도": "충북",
        "충청남도": "충남", "전북특별자치도": "전북", "전라북도": "전북",
        "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
        "제주특별자치도": "제주", "제주도": "제주",
    }
    for original, short in aliases.items():
        text = text.replace(original, short)
    return set(re.findall(r"[가-힣0-9A-Za-z-]+", text.casefold()))


def city_matches(city, location):
    wanted = region_tokens(city.name_ko)
    actual = region_tokens((location.city_name or "") + " " + (location.address or ""))
    return bool(wanted) and wanted.issubset(actual)


def lookup_error(result):
    code = result.error.code
    status = {"AUTH_ERROR": 503, "RATE_LIMITED": 429, "UPSTREAM_TIMEOUT": 504}.get(code, 502)
    return search_error("KAKAO_LOCAL", status, code, "카카오 장소 위치를 확인하지 못했어요. 잠시 후 다시 시도해 주세요.",
                        "KAKAO_REST_API_KEY" if code == "AUTH_ERROR" else None)


class ItineraryMapPlaceView(PrivateExternalPlaceView):
    http_method_names = ["get", "head", "options"]

    def get(self, request, tid, pk):
        trip = self.get_trip()
        item = get_object_or_404(trip.itineraries.select_related("city"), pk=pk)
        city = item.city
        empty = {"source": "NONE", "results": [], "auto_select": None}
        if (item.status == "CANCELLED" or item.kind not in {"VISIT", "ACTIVITY"}
                or city.country_id != "KR" or not city.is_enabled or not city.country.is_enabled
                or not trip.cities.filter(city_id=city.pk).exists()):
            return Response(empty)

        catalog = catalog_queryset(request.user).filter(city_id=city.pk)
        if item.destination_id:
            matches = list(catalog.filter(pk=item.destination_id))
        elif item.kakao_place_id:
            matches = []  # The saved place decides; a same-named catalog row may be somewhere else.
        else:
            matches = [p for p in catalog.exclude(latitude=None).exclude(longitude=None)
                       if name_key(p.name) == name_key(item.title)]
        if matches:
            rows = [public_place(place) for place in matches]
            return Response({"source": "DB", "results": rows, "auto_select": 0 if len(rows) == 1 else None})
        if item.destination_id or item.google_place_id:
            return Response(empty)

        query = f"{city.name_ko} {redact_private_text(item.title.strip())}"
        if len(item.title.strip()) < 2 or len(query) > 200:
            return Response(empty)
        if not KAKAO_LOCAL_POLICY.allows("coordinate", DataUse.DISPLAY):
            return search_error("KAKAO_LOCAL", 503, "MAP_DISPLAY_DISABLED", "지금은 장소 위치를 표시할 수 없어요.")
        before = (trip.plan_version, item.title, item.city_id, item.destination_id, item.google_place_id,
                  item.kakao_place_id, item.status)
        # Kakao has no lookup by ID, so search by name and keep only the saved place.
        size = 15 if item.kakao_place_id else 5
        result = KakaoLocalAdapter(os.environ.get("KAKAO_REST_API_KEY")).fetch(LocalSearchQuery(query, size=size))
        latest_trip = self.get_trip()
        latest = get_object_or_404(latest_trip.itineraries, pk=pk)
        if before != (latest_trip.plan_version, latest.title, latest.city_id,
                       latest.destination_id, latest.google_place_id, latest.kakao_place_id, latest.status):
            raise PlanConflict()
        if not result.ok:
            return lookup_error(result)
        rows = []
        for location in result.data:
            if location.coordinate is None or (item.kakao_place_id and location.external_id != item.kakao_place_id):
                continue
            url = f"https://place.map.kakao.com/{location.external_id}"
            rows.append({
                "name": location.name, "address": location.address, "map_url": url, "attributions": [],
                "latitude": location.coordinate.latitude, "longitude": location.coordinate.longitude,
                "attribution": "카카오맵", "source_url": url,
                "name_matches": name_key(location.name) == name_key(item.title),
                "city_matches": city_matches(city, location),
            })
        if item.kakao_place_id:
            rows = rows[:1]
        automatic = len(rows) == 1 and (bool(item.kakao_place_id)
                                        or rows[0]["name_matches"] and rows[0]["city_matches"])
        return Response({"source": "KAKAO_LOCAL", "results": rows,
                         "matched_by": "PLACE_ID" if item.kakao_place_id else "NAME",
                         "auto_select": 0 if automatic else None,
                         "fetched_at": result.fetched_at.isoformat()})
