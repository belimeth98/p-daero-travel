from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.generics import ListCreateAPIView
from rest_framework.response import Response

from .models import Trip, TripCity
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
            serializer.save(routes_need_recalculation=trip.routes_need_recalculation or changes_route)
        return Response(serializer.data)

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
            serializer.save()
            data = {**serializer.data, "plan_version": trip.plan_version}
        return Response(data)

    def delete(self, request, tid, pk):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request), recalculate=True):
            visit = get_object_or_404(trip.cities, pk=pk)
            if not trip.cities.exclude(pk=pk).exists():
                raise serializers.ValidationError({"city_id": "여행에는 방문 도시가 한 곳 이상 필요해요."})
            visit.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
