from django.db.models import Prefetch
from rest_framework import serializers, status
from rest_framework.generics import ListCreateAPIView
from rest_framework.response import Response

from .models import Trip, TripCity
from .serializers import TripSerializer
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
