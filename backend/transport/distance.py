"""Itinerary coordinates for route search and for hiding long-distance timetables.

Coordinates come from the catalog, or from a live Kakao Local search for places without one.
Nothing from the provider response is stored or cached.
"""
import os

from django.shortcuts import get_object_or_404
from django.utils.cache import add_never_cache_headers
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from assistant.chat import redact_private_text
from destinations.catalog import catalog_queryset
from destinations.enrichment import distance_km
from integrations.adapters.domestic.kakao_local import KAKAO_LOCAL_POLICY, KakaoLocalAdapter, LocalSearchQuery
from integrations.policies import DataUse
from trips.map_places import city_matches, name_key
from trips.models import Itinerary
from trips.versioning import OwnedTripView

# Below the limit (km) the timetable is not offered.
MINIMUM_KM = {"RAIL": 30, "BUS": 30, "FLIGHT": 200}


def place_keys(city, name):
    """The name itself and without a leading city name, such as "강릉 오죽헌" → "오죽헌"."""
    words = name.split()
    keys = {name_key(name)}
    if len(words) > 1 and words[0] in city.name_ko:
        keys.add(name_key(" ".join(words[1:])))
    return {key for key in keys if len(key) >= 2}


def itinerary_point(item):
    """(latitude, longitude) of a domestic itinerary, or None when it cannot be confirmed."""
    city = item.city
    if item.kind == Itinerary.Kind.FLIGHT or city.country_id != "KR":
        return None
    if item.destination_id:
        place = catalog_queryset().filter(pk=item.destination_id, city=city).first()
        if place and place.latitude is not None and place.longitude is not None:
            return float(place.latitude), float(place.longitude)
    title = redact_private_text(item.title.strip())
    query = f"{city.name_ko} {title}"
    if len(title) < 2 or len(query) > 200 or not KAKAO_LOCAL_POLICY.allows("coordinate", DataUse.CALCULATE):
        return None
    result = KakaoLocalAdapter(os.environ.get("KAKAO_REST_API_KEY")).fetch(LocalSearchQuery(query, size=10))
    if not result.ok:
        return None
    wanted = place_keys(city, title)
    for place in result.data:
        # Only the same name counts: "점심" must not turn into a restaurant that merely contains the word.
        if place_keys(city, place.name) & wanted and city_matches(city, place):
            return float(place.coordinate.latitude), float(place.coordinate.longitude)
    return None


class DistanceQuery(serializers.Serializer):
    from_itinerary_id = serializers.IntegerField(min_value=1)
    to_itinerary_id = serializers.IntegerField(min_value=1)


class TripSegmentDistanceThrottle(UserRateThrottle):
    scope = "trip_segment_distance"
    rate = "30/min"


class TripSegmentDistanceView(OwnedTripView):
    throttle_classes = [TripSegmentDistanceThrottle]

    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        add_never_cache_headers(response)
        return response

    def get(self, request, tid):
        trip = self.get_trip()
        query = DistanceQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        items = trip.itineraries.select_related("city")
        start = get_object_or_404(items, pk=query.validated_data["from_itinerary_id"])
        end = get_object_or_404(items, pk=query.validated_data["to_itinerary_id"])
        origin = itinerary_point(start)
        destination = itinerary_point(end) if origin else None
        if not destination:
            return Response({"distance_km": None, "hidden_modes": []})
        kilometres = distance_km(origin, destination)
        return Response({
            "distance_km": round(kilometres, 1),
            "hidden_modes": [mode for mode, minimum in MINIMUM_KM.items() if kilometres < minimum],
        })
