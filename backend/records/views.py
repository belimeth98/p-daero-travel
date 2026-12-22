from django.db import transaction
from django.utils.cache import add_never_cache_headers
from django.utils.functional import cached_property
from rest_framework import generics, serializers

from trips.versioning import OwnedTripView
from .serializers import VisitSerializer


class PrivateView(OwnedTripView):
    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        add_never_cache_headers(response)
        return response


class Period(serializers.Serializer):
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)


class Records(PrivateView):
    serializer_class = VisitSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    @cached_property
    def trip(self):
        return self.get_trip()

    def get_queryset(self):
        return self.serializer_class.Meta.model.objects.filter(trip=self.trip).select_related("itinerary")

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "trip": self.trip}

    def perform_create(self, serializer):
        serializer.save(trip=self.trip)

    def write(self, action, request, *args, **kwargs):
        with transaction.atomic():
            response = action(request, *args, **kwargs)
            if response.data is not None:
                response.data["plan_version"] = self.trip.plan_version
            return response


class RecordList(Records, generics.ListCreateAPIView):
    def get_queryset(self):
        return super().get_queryset().select_related("city")

    def post(self, request, *args, **kwargs):
        return self.write(super().post, request, *args, **kwargs)


class RecordDetail(Records, generics.RetrieveUpdateDestroyAPIView):
    def patch(self, request, *args, **kwargs):
        return self.write(super().patch, request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        return self.write(super().delete, request, *args, **kwargs)
