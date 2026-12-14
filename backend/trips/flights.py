from decimal import Decimal

from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response

from destinations.models import Currency
from transport.segments import invalidate_segments

from .itineraries import ItinerarySerializer, ItineraryView, require_deletion_confirmation
from .models import FlightSchedule, Itinerary
from .serializers import enabled_cities
from .versioning import change_plan, expected_version


class FlightSerializer(ItinerarySerializer):
    itinerary_id = serializers.IntegerField(source="pk", read_only=True)
    arrival_city_id = serializers.PrimaryKeyRelatedField(source="flight.arrival_city", queryset=enabled_cities())
    departure_airport = serializers.CharField(source="flight.departure_airport", max_length=150)
    arrival_airport = serializers.CharField(source="flight.arrival_airport", max_length=150)
    flight_number = serializers.CharField(source="flight.flight_number", max_length=20, required=False, allow_null=True)
    estimated_amount = serializers.DecimalField(source="flight.estimated_amount", max_digits=18, decimal_places=4,
                                                min_value=Decimal("0"), required=False, allow_null=True)
    currency_code = serializers.PrimaryKeyRelatedField(source="flight.currency", queryset=Currency.objects.all(),
                                                       required=False, allow_null=True)
    duration_seconds = serializers.SerializerMethodField()

    class Meta(ItinerarySerializer.Meta):
        fields = [field for field in ItinerarySerializer.Meta.fields if field not in {"destination_id", "flight_id"}] + [
            "itinerary_id", "arrival_city_id", "departure_airport", "arrival_airport", "flight_number",
            "estimated_amount", "currency_code", "duration_seconds",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["id"] = instance.flight.pk
        return data

    def get_duration_seconds(self, item):
        if item.start_at is not None:
            return (item.end_at - item.start_at).total_seconds()
        return None

    def validate(self, attrs):
        if attrs.get("kind", Itinerary.Kind.FLIGHT) != Itinerary.Kind.FLIGHT or "destination_id" in self.initial_data:
            raise serializers.ValidationError({"kind": "항공 일정에는 FLIGHT 유형과 출발·도착 공항을 사용해 주세요."})
        trip, current = self.context["trip"], self.instance
        previous_flight = current.flight if current else None
        flight = attrs.get("flight", {})
        arrival_city = flight.get("arrival_city", getattr(previous_flight, "arrival_city", None))
        departure_city = attrs.get("city", current.city if current else None)
        if arrival_city.country_id == departure_city.country_id:
            raise serializers.ValidationError({"arrival_city_id": "출발지와 다른 국가의 도착 도시를 선택해 주세요."})
        if arrival_city.pk != trip.departure_city_id and not trip.cities.filter(city=arrival_city).exists():
            raise serializers.ValidationError({"arrival_city_id": "여행의 방문 도시 또는 출발 도시를 선택해 주세요."})
        amount = flight.get("estimated_amount", getattr(previous_flight, "estimated_amount", None))
        currency = flight.get("currency", getattr(previous_flight, "currency", None))
        if amount is not None and currency is None:
            raise serializers.ValidationError({"currency_code": "예상 비용의 통화를 선택해 주세요."})
        if current is None:
            default_title = f'{flight["departure_airport"]} → {flight["arrival_airport"]}'
            attrs.setdefault("title", default_title[:Itinerary._meta.get_field("title").max_length])
            attrs.setdefault("is_fixed", True)
            attrs["kind"] = Itinerary.Kind.FLIGHT
        return self.validate_schedule_fields(attrs, arrival_city=arrival_city)

    def timezone_for(self, field, city):
        if self.instance is not None and field == "end_timezone":
            if city.pk == self.instance.flight.arrival_city_id:
                return self.instance.end_timezone
            return city.timezone
        return super().timezone_for(field, city)

    def create(self, validated_data):
        flight = validated_data.pop("flight")
        itinerary = super().create(validated_data)
        FlightSchedule.objects.create(itinerary=itinerary, **flight)
        return itinerary

    def update(self, instance, validated_data):
        flight_data = validated_data.pop("flight", {})
        itinerary = super().update(instance, validated_data)
        if flight_data:
            flight = itinerary.flight
            for field, value in flight_data.items():
                setattr(flight, field, value)
            flight.save()
        return itinerary


class FlightCollectionView(ItineraryView):
    serializer_class = FlightSerializer

    def post(self, request, tid):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request), recalculate=True):
            serializer = self.get_serializer(data=request.data, context={"trip": trip})
            serializer.is_valid(raise_exception=True)
            serializer.save(trip=trip)
            invalidate_segments(trip)
            return self.respond_to_change(serializer, trip, response_status=status.HTTP_201_CREATED)


class FlightDetailView(ItineraryView):
    serializer_class = FlightSerializer

    def get_flight_itinerary(self, trip, pk):
        return get_object_or_404(
            trip.itineraries.select_related("flight", "city"), flight__pk=pk, kind=Itinerary.Kind.FLIGHT,
        )

    def get(self, request, tid, pk):
        trip = self.get_trip()
        return Response(self.get_serializer(self.get_flight_itinerary(trip, pk)).data)

    def patch(self, request, tid, pk):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request), recalculate=True):
            item = self.get_flight_itinerary(trip, pk)
            serializer = self.get_serializer(item, data=request.data, partial=True, context={"trip": trip})
            serializer.is_valid(raise_exception=True)
            serializer.save()
            invalidate_segments(trip, itinerary_id=item.pk)
            return self.respond_to_change(serializer, trip)

    def delete(self, request, tid, pk):
        trip = self.get_trip()
        with change_plan(trip, expected_version(request), recalculate=True):
            item = self.get_flight_itinerary(trip, pk)
            require_deletion_confirmation(request, item)
            item.delete()
            invalidate_segments(trip)
        return Response(status=status.HTTP_204_NO_CONTENT)
