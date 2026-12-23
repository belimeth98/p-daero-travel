import os
from itertools import pairwise

from rest_framework import serializers
from rest_framework.response import Response

from common.dto import CoordinateDTO, LocationDTO, RouteQueryDTO
from common.enums import Mode
from destinations.catalog import catalog_queryset
from integrations.adapters.overseas.places import COUNTRIES, GooglePlacesAdapter, PlaceQuery
from integrations.adapters.overseas.routes import GoogleRoutesAdapter, ROUTES_POLICY
from integrations.policies import DataUse, ProviderPolicy
from transport.segments import active_itineraries, mode_allowed
from trips.itineraries import DayFilterSerializer
from trips.models import Itinerary
from .views import PrivateView


# Coordinates of a saved Google place are fetched for display on Google Maps and never stored.
PLACE_MAP_POLICY = ProviderPolicy(display_fields=frozenset({"name", "coordinate", "attributions"}))
MAX_PLACE_LOOKUPS = 30


def saved_place_points(rows):
    """Live lookup by saved Place ID, once per place."""
    if not PLACE_MAP_POLICY.allows("coordinate", DataUse.DISPLAY):
        return {}
    adapter = GooglePlacesAdapter(os.environ.get("GOOGLE_MAPS_SERVER_KEY"))
    found = {}
    for row in rows:
        key = (row["city__country_id"], row["google_place_id"])
        if key in found or len(found) >= MAX_PLACE_LOOKUPS:
            continue
        result = adapter.fetch(PlaceQuery(key[0], place_id=key[1]))
        place = result.data[0] if result.ok and result.data else None
        coordinate = place.location.coordinate if place else None
        found[key] = None if coordinate is None else {
            "name": place.location.name, "latitude": coordinate.latitude, "longitude": coordinate.longitude,
            "attributions": [credit.provider for credit in place.attributions],
        }
    return found


def itinerary_points(trip, day=None, lookup=()):
    """`lookup` holds the itinerary ids whose saved Google place may be fetched now."""
    rows = active_itineraries(trip)
    if day:
        rows = rows.filter(day_index__lte=day, end_day_index__gte=day)
    # An omitted stop must break adjacency even if both surrounding points have coordinates.
    rows = list(rows.values(
        "id", "city_id", "city__country_id", "destination_id", "google_place_id",
        "day_index", "end_day_index", "kind"))
    places = catalog_queryset().filter(
        provider="WIKIDATA", city__country_id__in=COUNTRIES, latitude__isnull=False, longitude__isnull=False,
    ).in_bulk({r["destination_id"] for r in rows if r["destination_id"]})
    saved = saved_place_points(
        r for r in rows if r["id"] in lookup and r["google_place_id"] and r["kind"] != Itinerary.Kind.FLIGHT
        and r["city__country_id"] in COUNTRIES)
    for row in rows:
        country = row.pop("city__country_id")
        external = saved.get((country, row["google_place_id"]))
        if external:
            yield {**row, **external, "country_code": country, "place_key": row["google_place_id"]}
            continue
        place = places.get(row["destination_id"])
        if row["kind"] == Itinerary.Kind.FLIGHT or not place or place.city_id != row["city_id"]:
            yield None
            continue
        yield {**row, "name": place.name, "latitude": float(place.latitude), "longitude": float(place.longitude),
               "country_code": place.city.country_id, "place_key": row["destination_id"]}


def adjacent(points):
    for origin, destination in pairwise(points):
        if (origin and destination and origin["country_code"] == destination["country_code"]
                and origin["end_day_index"] == destination["day_index"]
                and origin["place_key"] != destination["place_key"]):
            yield origin, destination


class TripMap(PrivateView):
    """City centers and approved catalog coordinates only. Do not return private labels."""
    def get(self, request, tid):
        trip = self.get_trip()
        params = DayFilterSerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        day = params.validated_data.get("day_index")
        if day and day > trip.duration_days:
            raise serializers.ValidationError({"day_index": "여행 기간을 벗어난 날짜입니다."})
        if day:
            rows = trip.itineraries.filter(day_index__lte=day, end_day_index__gte=day).exclude(
                status=Itinerary.Status.CANCELLED).order_by("day_index", "sort_order", "pk")
        else:
            rows = trip.cities.order_by("visit_order")
        markers = []
        for row in rows.select_related("city").filter(city__is_enabled=True, city__country__is_enabled=True):
            city = row.city
            if city.country_id == "KR":
                continue
            if day and markers and markers[-1]["city_id"] == city.pk:
                continue
            markers.append({"city_id": city.pk, "name": city.name_ko, "country_code": city.country_id,
                            "latitude": city.latitude, "longitude": city.longitude})
        # Place lookups cost money, so they happen only when the map is opened.
        wanted = ()
        if request.query_params.get("places") == "1":
            wanted = set(active_itineraries(trip).values_list("id", flat=True))
        points = list(itinerary_points(trip, day, wanted))
        links = [{"from_id": a["id"], "to_id": b["id"]} for a, b in adjacent(points)]
        unresolved = 0
        if wanted:
            saved = active_itineraries(trip).exclude(google_place_id=None).filter(city__country_id__in=COUNTRIES)
            if day:
                saved = saved.filter(day_index__lte=day, end_day_index__gte=day)
            shown = {p["id"] for p in points if p}
            unresolved = sum(pk not in shown for pk in saved.values_list("id", flat=True))
        return Response({"provider": "GOOGLE_MAPS", "scope": "CITY_CENTERS", "day_index": day,
                         "markers": markers, "stops": [p for p in points if p], "connections": links,
                         "route_enabled": bool(os.environ.get("GOOGLE_MAPS_SERVER_KEY", "").strip()),
                         "routes": [], "unresolved": unresolved, "plan_version": trip.plan_version})


class RouteSelection(serializers.Serializer):
    from_id = serializers.IntegerField(min_value=1)
    to_id = serializers.IntegerField(min_value=1)
    mode = serializers.ChoiceField(choices=["WALK", "CAR", "TRANSIT"])


def waypoint(point):
    return LocationDTO(name=point["name"], country_code=point["country_code"], location_type="COORDINATE",
                       coordinate=CoordinateDTO(latitude=point["latitude"], longitude=point["longitude"]))


class MapRoute(PrivateView):
    """Request one transient Google Maps route, never a persisted transport selection."""
    def post(self, request, tid):
        trip = self.get_trip()
        form = RouteSelection(data=request.data)
        form.is_valid(raise_exception=True)
        args = form.validated_data
        pair = next(((a, b) for a, b in adjacent(itinerary_points(trip, lookup={args["from_id"], args["to_id"]}))
                     if (a["id"], b["id"]) == (args["from_id"], args["to_id"])), None)
        if not pair:
            raise serializers.ValidationError("현재 일정에서 연속된 두 해외 관광지를 선택해 주세요.")
        mode = Mode(args["mode"])
        if not mode_allowed(mode.value, trip.allowed_modes):
            raise serializers.ValidationError("여행에서 허용한 이동 수단을 선택해 주세요.")
        key = os.environ.get("GOOGLE_MAPS_SERVER_KEY", "").strip()
        if not key or not ROUTES_POLICY.allows("geometry", DataUse.DISPLAY):
            return Response({"available": False, "message": "앱 내 경로 조회를 사용할 수 없어요."})
        query = RouteQueryDTO(origin=waypoint(pair[0]), destination=waypoint(pair[1]))
        result = GoogleRoutesAdapter(key, mode, include_geometry=True).fetch(query)
        if not result.ok:
            return Response({"available": False, "message": result.error.message})
        route = next((candidate for candidate in result.data if candidate.geometry), None)
        if not route:
            return Response({"available": False, "message": "표시할 수 있는 경로가 없어요."})
        return Response({"available": True, "provider": "GOOGLE_ROUTES", "mode": route.mode.value,
                         "warnings": result.warnings,
                         "path": [{"lat": p.latitude, "lng": p.longitude} for p in route.geometry]})
