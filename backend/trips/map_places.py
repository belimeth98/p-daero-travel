"""Resolve saved itinerary names for a request-only Google map display."""
import os
import re

from django.shortcuts import get_object_or_404
from rest_framework.response import Response

from assistant.chat import redact_private_text
from destinations.catalog import catalog_queryset, public_place
from destinations.standards import fingerprint
from integrations.adapters.overseas.places import GooglePlacesAdapter, PlaceQuery
from integrations.place_previews import preview, search_error
from integrations.policies import DataUse, ProviderPolicy

from .external_places import PrivateExternalPlaceView, lookup_error
from .versioning import PlanConflict


# Map display is separate from generic Places search, registration and AI export.
MAP_PLACE_POLICY = ProviderPolicy(display_fields=frozenset({
    "name", "address", "coordinate", "provider", "map_url", "attributions",
}))


class GoogleItineraryMapAdapter(GooglePlacesAdapter):
    countries = frozenset({"KR"})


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
        if not MAP_PLACE_POLICY.allows("coordinate", DataUse.DISPLAY):
            return search_error("GOOGLE_PLACES", 503, "MAP_DISPLAY_DISABLED", "지금은 장소 위치를 표시할 수 없어요.")
        before = (trip.plan_version, item.title, item.city_id, item.destination_id, item.google_place_id, item.status)
        result = GoogleItineraryMapAdapter(os.environ.get("GOOGLE_MAPS_SERVER_KEY")).fetch(
            PlaceQuery("KR", text=query, limit=5),
        )
        latest_trip = self.get_trip()
        latest = get_object_or_404(latest_trip.itineraries, pk=pk)
        if before != (latest_trip.plan_version, latest.title, latest.city_id,
                       latest.destination_id, latest.google_place_id, latest.status):
            raise PlanConflict()
        if not result.ok:
            return lookup_error(result)
        rows = []
        for place in result.data:
            location = place.location
            if location.coordinate is None:
                continue
            row = preview(place, "GOOGLE_PLACES", MAP_PLACE_POLICY)
            # The map-only policy has no persistence permissions. Never return registration actions.
            rows.append({key: row[key] for key in ("name", "address", "map_url", "attributions")
                         if key in row} | {
                "latitude": location.coordinate.latitude, "longitude": location.coordinate.longitude,
                "attribution": "Google Maps", "source_url": row.get("map_url", ""),
                "name_matches": name_key(location.name) == name_key(item.title),
                "city_matches": city_matches(city, location),
            })
        automatic = len(rows) == 1 and rows[0]["name_matches"] and rows[0]["city_matches"]
        return Response({"source": "GOOGLE_PLACES", "results": rows,
                         "auto_select": 0 if automatic else None,
                         "fetched_at": result.fetched_at.isoformat()})
