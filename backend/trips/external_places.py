"""Register only Google Place IDs; details remain request-only projections."""
import os

from django.db.models import Max
from django.shortcuts import get_object_or_404
from django.utils.cache import add_never_cache_headers
from rest_framework import serializers
from rest_framework.response import Response

from integrations.adapters.overseas.places import COUNTRIES, PLACE_POLICY, GooglePlacesAdapter, PlaceQuery
from integrations.place_previews import preview, search_error
from integrations.policies import DataUse
from transport.segments import invalidate_segments

from .day_order import order_day
from . import place_lookup
from .itineraries import ItinerarySerializer
from .versioning import OwnedTripView, PlanConflict, PlanVersionSerializer, change_plan


class RegistrationInput(PlanVersionSerializer):
    google_place_id = serializers.RegexField(r"^[A-Za-z0-9_-]{1,255}$")
    city_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    day_index = serializers.IntegerField(min_value=1, max_value=2147483647)
    local_start_time = serializers.TimeField(required=False, allow_null=True, default=None)
    local_end_time = serializers.TimeField(required=False, allow_null=True, default=None)
    start_utc_offset_minutes = serializers.IntegerField(min_value=-840, max_value=840, required=False, allow_null=True)
    end_utc_offset_minutes = serializers.IntegerField(min_value=-840, max_value=840, required=False, allow_null=True)
    confirm_location = serializers.BooleanField()

    def validate(self, attrs):
        if set(self.initial_data) - set(self.fields):
            raise serializers.ValidationError("장소 상세 정보 대신 등록에 필요한 ID와 일정 조건만 보내 주세요.")
        if not attrs["confirm_location"]:
            raise serializers.ValidationError({"confirm_location": "장소 위치와 등록할 도시를 확인해 주세요."})
        return attrs


def visit_city(trip, city_id):
    visit = trip.cities.select_related("city").filter(
        city_id=city_id, city__is_enabled=True, city__country__is_enabled=True,
    ).order_by("visit_order").first()
    if visit is None or visit.city.country_id not in COUNTRIES:
        raise serializers.ValidationError({"city_id": "Google 장소를 연결할 수 있는 여행의 해외 도시를 선택해 주세요."})
    return visit.city


def fetch_place(city, place_id):
    return GooglePlacesAdapter(os.environ.get("GOOGLE_MAPS_SERVER_KEY")).fetch(
        PlaceQuery(city.country_id, place_id=place_id),
    )


def lookup_error(result):
    if result.ok and result.data:
        return None
    if result.ok:
        return search_error("GOOGLE_PLACES", 404, "PLACE_UNAVAILABLE", "장소를 확인할 수 없거나 선택한 국가의 장소가 아니에요.")
    code = result.error.code
    status = {"AUTH_ERROR": 503, "RATE_LIMITED": 429, "UPSTREAM_TIMEOUT": 504}.get(code, 502)
    message = {
        "AUTH_ERROR": "Google 장소 정보의 API 키 또는 사용 권한을 확인해 주세요.",
        "RATE_LIMITED": "Google 장소 조회 한도에 도달했어요. 잠시 후 다시 시도해 주세요.",
        "UPSTREAM_TIMEOUT": "Google 장소 조회가 늦어지고 있어요. 다시 시도해 주세요.",
    }.get(code, "Google 장소 정보를 확인하지 못했어요. 잠시 후 다시 시도해 주세요.")
    return search_error("GOOGLE_PLACES", status, code, message,
                        "GOOGLE_MAPS_SERVER_KEY" if code == "AUTH_ERROR" else None)


def details_response(result):
    return {"source": "GOOGLE_PLACES", "results": [preview(result.data[0], "GOOGLE_PLACES", PLACE_POLICY)],
            "fetched_at": result.fetched_at.isoformat(), "attribution": "Google Maps",
            "notice": "지금 조회한 장소 정보예요. 이름·주소는 저장하지 않고 Google Place ID만 연결해요."}


class PrivateExternalPlaceView(OwnedTripView):
    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        add_never_cache_headers(response)
        return response


class PlaceLookupInput(serializers.Serializer):
    city_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    query = serializers.CharField(min_length=2, max_length=120)


class PlaceLookupView(PrivateExternalPlaceView):
    """Live results for the manual itinerary form; nothing is stored."""
    def post(self, request, tid):
        trip = self.get_trip()
        form = PlaceLookupInput(data=request.data)
        form.is_valid(raise_exception=True)
        city = place_lookup.lookup_city(trip, form.validated_data["city_id"])
        provider, result = place_lookup.search(city, form.validated_data["query"])
        failed = place_lookup.failure(provider, result)
        if failed is not None:
            return failed
        return Response({"source": provider, "results": place_lookup.projections(provider, result)})


class ExternalPlaceItineraryView(PrivateExternalPlaceView):
    def post(self, request, tid):
        trip = self.get_trip()
        form = RegistrationInput(data=request.data)
        form.is_valid(raise_exception=True)
        values = form.validated_data
        version = values["expected_plan_version"]
        if trip.plan_version != version:
            raise PlanConflict()
        if not PLACE_POLICY.allows("external_id", DataUse.PERSIST):
            return search_error("GOOGLE_PLACES", 503, "PLACE_STORAGE_DISABLED", "현재 정책에서 Google 장소 ID 저장이 허용되지 않아요.")
        city = visit_city(trip, values["city_id"])
        # Validate day/time before incurring a provider call.
        fields = {key: value for key, value in values.items() if key in {
            "city_id", "day_index", "local_start_time", "local_end_time",
            "start_utc_offset_minutes", "end_utc_offset_minutes",
        }}
        fields.update(title="Google 장소 방문", kind="VISIT", is_fixed=True,
                      end_day_index=values["day_index"], sort_order=1)
        initial = ItinerarySerializer(data=fields, context={"trip": trip, "check_slot": False})
        initial.is_valid(raise_exception=True)
        result = fetch_place(city, values["google_place_id"])
        failed = lookup_error(result)
        if failed is not None:
            return failed
        with change_plan(trip, version, recalculate=True):
            visit_city(trip, values["city_id"])
            fields["sort_order"] = (trip.itineraries.filter(day_index=values["day_index"]).aggregate(
                last=Max("sort_order"))["last"] or 0) + 1
            item = ItinerarySerializer(data=fields, context={"trip": trip})
            item.is_valid(raise_exception=True)
            # No names, addresses, coordinates, notes or opaque copies of them.
            saved = item.save(trip=trip, google_place_id=result.data[0].external_id)
            order_day(trip, saved.day_index)
            saved.refresh_from_db(fields=["sort_order"])
            invalidate_segments(trip)
            return Response({**ItinerarySerializer(saved).data, "plan_version": trip.plan_version,
                             "place_preview": details_response(result)}, status=201)


class ItineraryExternalPlaceView(PrivateExternalPlaceView):
    def get(self, request, tid, pk):
        trip = self.get_trip()
        item = get_object_or_404(trip.itineraries, pk=pk)
        if not item.google_place_id:
            return search_error("GOOGLE_PLACES", 404, "PLACE_REFERENCE_MISSING", "연결된 외부 장소가 없는 일정이에요.")
        city = visit_city(trip, item.city_id)
        result = fetch_place(city, item.google_place_id)
        failed = lookup_error(result)
        if failed is not None:
            return failed
        latest = self.get_trip()
        if (latest.plan_version != trip.plan_version or not latest.itineraries.filter(
            pk=item.pk, google_place_id=item.google_place_id,
        ).exists()):
            raise PlanConflict()
        return Response(details_response(result))
