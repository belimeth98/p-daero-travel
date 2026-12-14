from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.generics import ListCreateAPIView
from rest_framework.response import Response

from transport.segments import invalidate_segments

from .models import Itinerary, Trip, TripCity
from .scheduling import TIMING_FIELDS, resolve_times
from .serializers import TripCitySerializer, TripSerializer
from .versioning import OwnedTripView, change_plan, expected_version


class TripFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Trip.Status.choices, required=False)
    q = serializers.CharField(max_length=150, required=False, allow_blank=True)


class TripListView(ListCreateAPIView):
    serializer_class = TripSerializer

    def get_queryset(self):
        filters = TripFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        queryset = Trip.objects.filter(user=self.request.user).select_related("departure_city").prefetch_related(
            Prefetch("cities", queryset=TripCity.objects.select_related("city")),
        )
        if "status" in filters.validated_data:
            queryset = queryset.filter(status=filters.validated_data["status"])
        if filters.validated_data.get("q"):
            queryset = queryset.filter(title__icontains=filters.validated_data["q"])
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class TripDetailView(OwnedTripView):
    serializer_class = TripSerializer
    ROUTE_FIELDS = {
        "departure_city", "start_date", "duration_days", "party_size", "base_currency", "budget",
        "budget_is_hard_limit", "allowed_modes", "priority", "fuel_efficiency_km_per_l", "fuel_type",
    }

    def get(self, request, tid):
        return Response(self.get_serializer(self.get_trip()).data)

    def patch(self, request, tid):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request)):
            serializer = self.get_serializer(trip, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            changes_route = any(getattr(trip, field) != value
                                for field, value in serializer.validated_data.items() if field in self.ROUTE_FIELDS)
            old_period = trip.start_date, trip.duration_days
            if "departure_city" in serializer.validated_data:
                self.check_departure_usage(trip, serializer.validated_data["departure_city"])
            serializer.save(routes_need_recalculation=trip.routes_need_recalculation or changes_route)
            if old_period != (trip.start_date, trip.duration_days):
                self.update_itinerary_dates(trip)
            if changes_route:
                invalidate_segments(trip, all_routes=True)
        return Response(serializer.data)

    def check_departure_usage(self, trip, new_city):
        previous_id = trip.departure_city_id
        if previous_id is None or (new_city is not None and new_city.pk == previous_id):
            return
        if not trip.cities.filter(city_id=previous_id).exists() and trip.itineraries.filter(
            Q(city_id=previous_id) | Q(flight__arrival_city_id=previous_id), kind=Itinerary.Kind.FLIGHT,
        ).exists():
            raise serializers.ValidationError({"departure_city_id": "출발 도시에 연결된 항공 일정을 먼저 변경해 주세요."})

    def update_itinerary_dates(self, trip):
        items = []
        for item in trip.itineraries.all():
            try:
                times = resolve_times(trip, {field: getattr(item, field) for field in TIMING_FIELDS},
                                      flight=item.kind == Itinerary.Kind.FLIGHT)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({
                    "itineraries": {item.pk: exc.detail},
                }) from exc
            item.start_at, item.end_at = times["start_at"], times["end_at"]
            items.append(item)
        Itinerary.objects.bulk_update(items, ["start_at", "end_at"])

    def delete(self, request, tid):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request)):
            trip.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TripCityCollectionView(OwnedTripView):
    serializer_class = TripCitySerializer

    def get(self, request, tid):
        visits = self.get_trip().cities.select_related("city")
        return self.get_paginated_response(self.get_serializer(self.paginate_queryset(visits), many=True).data)

    def post(self, request, tid):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request), recalculate=True):
            serializer = self.get_serializer(data=request.data, context={"trip": trip})
            serializer.is_valid(raise_exception=True)
            serializer.save(trip=trip)
            data = {**serializer.data, "plan_version": trip.plan_version}
        return Response(data, status=status.HTTP_201_CREATED)


class TripCityDetailView(OwnedTripView):
    serializer_class = TripCitySerializer

    def patch(self, request, tid, pk):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request), recalculate=True):
            visit = get_object_or_404(trip.cities.select_related("city"), pk=pk)
            serializer = self.get_serializer(visit, data=request.data, partial=True, context={"trip": trip})
            serializer.is_valid(raise_exception=True)
            new_city = serializer.validated_data.get("city")
            if new_city is not None and new_city.pk != visit.city_id:
                self.check_city_usage(trip, visit)
            serializer.save()
            data = {**serializer.data, "plan_version": trip.plan_version}
        return Response(data)

    def delete(self, request, tid, pk):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request), recalculate=True):
            visit = get_object_or_404(trip.cities, pk=pk)
            if not trip.cities.exclude(pk=pk).exists():
                raise serializers.ValidationError({"city_id": "여행에는 방문 도시가 한 곳 이상 필요해요."})
            self.check_city_usage(trip, visit)
            visit.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def check_city_usage(self, trip, visit):
        if visit.itineraries.exists():
            raise serializers.ValidationError({"city_id": "이 도시에 연결된 일정을 먼저 변경해 주세요."})
        if not trip.cities.filter(city_id=visit.city_id).exclude(pk=visit.pk).exists():
            dependencies = trip.itineraries.filter(Q(city_id=visit.city_id) | Q(flight__arrival_city_id=visit.city_id))
            if visit.city_id == trip.departure_city_id:
                dependencies = dependencies.exclude(kind=Itinerary.Kind.FLIGHT)
            if dependencies.exists():
                raise serializers.ValidationError({"city_id": "이 도시에 연결된 일정을 먼저 변경해 주세요."})
