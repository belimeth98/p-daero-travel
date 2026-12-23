from datetime import UTC

from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.response import Response

from destinations.catalog import catalog_policy, catalog_queryset
from destinations.models import Destination
from integrations.policies import DataUse
from transport.segments import invalidate_segments

from .day_order import order_day
from .models import Itinerary, TripCity
from .journey_boundaries import journey_boundary
from .scheduling import TIMING_FIELDS, day_date, default_end_time, resolve_times
from .serializers import enabled_cities
from . import place_lookup
from .place_lookup import lookup_city
from .versioning import MAX_VERSION, OwnedTripView, PlanConflict, change_plan, expected_version


class ItinerarySerializer(serializers.ModelSerializer):
    city_id = serializers.PrimaryKeyRelatedField(source="city", queryset=enabled_cities())
    trip_city_id = serializers.PrimaryKeyRelatedField(
        source="trip_city", queryset=TripCity.objects.none(), required=False, allow_null=True,
    )
    destination_id = serializers.PrimaryKeyRelatedField(
        source="destination", queryset=Destination.objects.none(), required=False, allow_null=True,
    )
    google_place_id = serializers.CharField(read_only=True, allow_null=True)
    kakao_place_id = serializers.CharField(read_only=True, allow_null=True)
    kakao_place_url = serializers.CharField(read_only=True, allow_null=True)
    flight_id = serializers.IntegerField(source="flight.pk", read_only=True, allow_null=True)
    journey_boundary = serializers.SerializerMethodField()
    title = serializers.CharField(max_length=200, required=False)
    end_day_index = serializers.IntegerField(min_value=1, max_value=2147483647, required=False)
    start_timezone = serializers.CharField(max_length=64, required=False)
    end_timezone = serializers.CharField(max_length=64, required=False)
    start_utc_offset_minutes = serializers.IntegerField(min_value=-840, max_value=840, required=False, allow_null=True)
    end_utc_offset_minutes = serializers.IntegerField(min_value=-840, max_value=840, required=False, allow_null=True)
    start_date = serializers.SerializerMethodField()
    end_date = serializers.SerializerMethodField()
    start_at = serializers.DateTimeField(read_only=True, default_timezone=UTC)
    end_at = serializers.DateTimeField(read_only=True, default_timezone=UTC)
    confirm = serializers.BooleanField(write_only=True, required=False)

    class Meta:
        model = Itinerary
        fields = [
            "id", "city_id", "trip_city_id", "destination_id", "google_place_id",
            "kakao_place_id", "kakao_place_url", "flight_id", "title", "kind", "day_index",
            "end_day_index", "sort_order",
            "start_date", "end_date", "local_start_time", "local_end_time", "start_timezone", "end_timezone",
            "start_utc_offset_minutes", "end_utc_offset_minutes", "start_at", "end_at", "is_fixed", "status",
            "private_note", "confirm", "journey_boundary",
        ]

    def get_start_date(self, item):
        return day_date(item.trip, item.day_index)

    def get_journey_boundary(self, item):
        return journey_boundary(item)

    def get_end_date(self, item):
        return day_date(item.trip, item.end_day_index)

    def get_fields(self):
        fields = super().get_fields()
        if "trip" in self.context:
            fields["trip_city_id"].queryset = self.context["trip"].cities.all()
        if "destination_id" in fields:
            # Evaluate the expiration cutoff once per request, not at module import.
            fields["destination_id"].queryset = catalog_queryset().filter(city__isnull=False)
        return fields

    def validate(self, attrs):
        for name in ("google_place_id", "kakao_place_id", "kakao_place_url"):
            if name in self.initial_data:
                raise serializers.ValidationError({name: "장소 검색 결과는 external_place로 연결해 주세요."})
        if self.instance and (self.instance.google_place_id or self.instance.kakao_place_id):
            if attrs.get("destination") is not None or ("city" in attrs and attrs["city"].pk != self.instance.city_id):
                raise serializers.ValidationError("외부 장소가 연결된 일정의 도시·관광지는 바꿀 수 없어요. 새 일정을 등록해 주세요.")
        if attrs.get("kind") == Itinerary.Kind.FLIGHT:
            raise serializers.ValidationError({"kind": "항공 일정은 flights API에서 작성해 주세요."})
        current = self.instance
        destination = attrs.get("destination", current.destination if current else None)
        if destination is not None and (current is None or {"destination", "city"}.intersection(attrs)):
            city = attrs.get("city", current.city if current else None)
            if destination.city_id != city.pk:
                raise serializers.ValidationError({"destination_id": "일정과 같은 도시의 관광지를 선택해 주세요."})
        if current is None and "title" not in attrs:
            if destination is None or not catalog_policy(destination.provider).allows("name", DataUse.PERSIST):
                raise serializers.ValidationError({"title": "일정 이름을 입력해 주세요."})
            attrs["title"] = destination.name
        return self.validate_schedule_fields(attrs)

    def validate_schedule_fields(self, attrs, *, arrival_city=None):
        trip, current = self.context["trip"], self.instance
        confirm = attrs.pop("confirm", False)
        if current is not None and not attrs:
            raise serializers.ValidationError("수정할 일정 정보를 보내 주세요.")
        if current is not None and (current.is_fixed or current.status == Itinerary.Status.VISITED):
            if not confirm and set(attrs) - {"is_fixed", "status"}:
                raise serializers.ValidationError({"confirm": "고정 또는 방문 완료 일정을 수정하려면 확인이 필요해요."})

        city = attrs.get("city", current.city if current else None)
        trip_city = attrs.get("trip_city", current.trip_city if current else None)
        is_visit_city = trip.cities.filter(city=city).exists()
        if not is_visit_city and not (arrival_city and city.pk == trip.departure_city_id):
            raise serializers.ValidationError({"city_id": "여행의 방문 도시를 선택해 주세요."})
        if trip_city and (trip_city.trip_id != trip.pk or trip_city.city_id != city.pk):
            raise serializers.ValidationError({"trip_city_id": "여행과 일정 도시에 일치하는 방문 도시를 선택해 주세요."})
        fields = {name: attrs.get(name, getattr(current, name, None)) for name in TIMING_FIELDS}
        if fields["end_day_index"] is None:
            fields["end_day_index"] = fields["day_index"]

        # A visit with only a start time lasts one hour by default; the user may enter an exact end time instead.
        if (arrival_city is None and fields["local_start_time"] is not None and fields["local_end_time"] is None
                and fields["end_day_index"] == fields["day_index"]
                and (current is None or "local_start_time" in attrs)):
            fields["local_end_time"] = default_end_time(fields["local_start_time"])

        end_city = arrival_city or city
        for field, zone_city in (("start_timezone", city), ("end_timezone", end_city)):
            allowed_zone = self.timezone_for(field, zone_city)
            if field in attrs and attrs[field] != allowed_zone:
                raise serializers.ValidationError({field: "일정 도시의 IANA 시간대를 사용해 주세요."})
            fields[field] = allowed_zone

        slot = trip.itineraries.filter(day_index=fields["day_index"],
                                       sort_order=attrs.get("sort_order", current.sort_order if current else None))
        if current is not None:
            slot = slot.exclude(pk=current.pk)
        if self.context.get("check_slot", True) and slot.exists():
            raise serializers.ValidationError({"sort_order": "같은 일차에 이미 사용 중인 일정 순서예요."})

        return {**attrs, **fields, **resolve_times(trip, fields, flight=arrival_city is not None)}

    def timezone_for(self, field, city):
        if self.instance is not None and city.pk == self.instance.city_id:
            return getattr(self.instance, field)
        return city.timezone


class DayFilterSerializer(serializers.Serializer):
    day_index = serializers.IntegerField(min_value=1, max_value=2147483647, required=False)


class ItineraryView(OwnedTripView):
    serializer_class = ItinerarySerializer

    def get_itinerary(self, trip, pk):
        return get_object_or_404(trip.itineraries.select_related("trip", "flight"), pk=pk)

    def keep_clock_order(self, trip, item):
        order_day(trip, item.day_index)
        item.refresh_from_db(fields=["sort_order"])

    def respond_to_change(self, serializer, trip, *, response_status=status.HTTP_200_OK):
        return Response({**serializer.data, "plan_version": trip.plan_version}, status=response_status)

    def external_place(self, request, trip, current=None):
        """Returns (serializer data, place fields to store, error response)."""
        if "external_place" not in request.data:
            return request.data, {}, None
        if trip.plan_version != expected_version(request):
            raise PlanConflict()
        form = ExternalPlaceInput(data=request.data["external_place"])
        form.is_valid(raise_exception=True)
        data = {key: value for key, value in request.data.items() if key != "external_place"}
        data.setdefault("title", current.title if current else form.validated_data["query"])
        serializer = self.get_serializer(current, data=data, partial=current is not None,
                                         context={"trip": trip, "check_slot": False})
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        if values.get("destination", current.destination if current else None) is not None:
            raise serializers.ValidationError({"external_place": "DB 관광지 연결과 함께 저장할 수 없어요."})
        city = values.get("city") or (current.city if current else None)
        reference, failed = place_lookup.resolve(
            lookup_city(trip, city.pk if city else None), form.validated_data["id"], form.validated_data["query"])
        return data, reference, failed


class ItineraryCollectionView(ItineraryView):
    def get(self, request, tid):
        trip = self.get_trip()
        filters = DayFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        items = trip.itineraries.select_related("trip", "flight")
        if "day_index" in filters.validated_data:
            items = items.filter(day_index=filters.validated_data["day_index"])
        return self.get_paginated_response(self.get_serializer(self.paginate_queryset(items), many=True).data)

    def post(self, request, tid):
        trip = self.get_trip()
        data, reference, failed = self.external_place(request, trip)
        if failed is not None:
            return failed
        with change_plan(trip, expected_version(request), recalculate=True):
            serializer = self.get_serializer(data=data, context={"trip": trip})
            serializer.is_valid(raise_exception=True)
            self.keep_clock_order(trip, serializer.save(trip=trip, **reference))
            invalidate_segments(trip)
            return self.respond_to_change(serializer, trip, response_status=status.HTTP_201_CREATED)


class ExternalPlaceInput(serializers.Serializer):
    id = serializers.RegexField(r"^[A-Za-z0-9_-]{1,255}$")
    query = serializers.CharField(min_length=2, max_length=120)


def require_deletion_confirmation(request, item):
    if (item.is_fixed or item.status == Itinerary.Status.VISITED) and request.query_params.get("confirm") != "true":
        raise serializers.ValidationError({"confirm": "고정 또는 방문 완료 일정을 삭제하려면 확인이 필요해요."})


class ItineraryDetailView(ItineraryView):
    def get(self, request, tid, pk):
        trip = self.get_trip()
        return Response(self.get_serializer(self.get_itinerary(trip, pk)).data)

    def patch(self, request, tid, pk):
        trip = self.get_trip()
        current = self.get_itinerary(trip, pk) if "external_place" in request.data else None
        data, reference, failed = self.external_place(request, trip, current)
        if failed is not None:
            return failed
        with change_plan(trip, expected_version(request)):
            item = self.get_itinerary(trip, pk)
            if item.kind == Itinerary.Kind.FLIGHT:
                raise serializers.ValidationError({"kind": "항공 일정은 flights API에서 수정해 주세요."})
            serializer = self.get_serializer(item, data=data, partial=True, context={"trip": trip})
            serializer.is_valid(raise_exception=True)
            route_fields = {*TIMING_FIELDS, "city", "trip_city", "destination", "kind", "is_fixed", "status", "sort_order"}
            changed = {field for field, value in serializer.validated_data.items()
                       if field in route_fields and getattr(item, field) != value}
            # Marking a stop visited (or undoing it) does not unspend the fare paid to get there.
            visit_only = changed == {"status"} and {item.status, serializer.validated_data["status"]} <= {
                Itinerary.Status.PLANNED, Itinerary.Status.VISITED}
            if any(getattr(item, field) != value for field, value in reference.items()):
                changed, visit_only = changed | set(reference), False
            serializer.save(**reference)
            # A position the user set by hand stays; a new time or day moves the entry.
            if changed & set(TIMING_FIELDS):
                self.keep_clock_order(trip, item)
            if changed:
                invalidate_segments(trip, itinerary_id=item.pk, keep_fares=visit_only)
                trip.routes_need_recalculation = True
                trip.save(update_fields=["routes_need_recalculation"])
            return self.respond_to_change(serializer, trip)

    def delete(self, request, tid, pk):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request), recalculate=True):
            item = self.get_itinerary(trip, pk)
            if item.kind == Itinerary.Kind.FLIGHT:
                raise serializers.ValidationError({"kind": "항공 일정은 flights API에서 삭제해 주세요."})
            require_deletion_confirmation(request, item)
            item.delete()
            invalidate_segments(trip)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ValidationSerializer(DayFilterSerializer):
    itinerary_ids = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=MAX_VERSION),
                                          allow_empty=False, required=False)


@method_decorator(never_cache, name="dispatch")
class ItineraryValidationView(OwnedTripView):
    serializer_class = ValidationSerializer

    def post(self, request, tid):
        trip = self.get_trip()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        items = trip.itineraries.all()
        if "day_index" in serializer.validated_data:
            day_index = serializer.validated_data["day_index"]
            if day_index > trip.duration_days:
                raise serializers.ValidationError({"day_index": "여행 기간 안의 일차를 선택해 주세요."})
            items = items.filter(day_index__lte=day_index, end_day_index__gte=day_index) | items.filter(
                day_index__gte=day_index, end_day_index__lte=day_index,
            )
        if "itinerary_ids" in serializer.validated_data:
            selected = set(serializer.validated_data["itinerary_ids"])
            items = list(items.filter(pk__in=selected))
            if {item.pk for item in items} != selected:
                raise serializers.ValidationError({"itinerary_ids": "조건에 맞는 이 여행의 일정만 선택해 주세요."})
        from .travel_validation import validate_trip_schedule
        selected = {item.pk for item in items}
        report = validate_trip_schedule(trip, focus_ids=selected)
        if trip.__class__.objects.filter(pk=trip.pk).values_list("plan_version", flat=True).first() != trip.plan_version:
            from .versioning import PlanConflict
            raise PlanConflict()
        return Response(report)
