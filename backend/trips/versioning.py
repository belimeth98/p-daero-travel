import re
from contextlib import contextmanager

from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException
from rest_framework.generics import GenericAPIView

from .models import Trip


MAX_VERSION = 2**63 - 1


class PlanConflict(APIException):
    status_code = 409


class PlanVersionSerializer(serializers.Serializer):
    expected_plan_version = serializers.IntegerField(min_value=1, max_value=MAX_VERSION)


def expected_version(request):
    if request.method == "DELETE":
        match = re.fullmatch(r'(?:"([1-9][0-9]{0,18})"|([1-9][0-9]{0,18}))',
                             request.headers.get("If-Match", ""))
        if match is None:
            raise serializers.ValidationError({"expected_plan_version": "If-Match에 계획 버전을 보내 주세요."})
        value = match.group(1) or match.group(2)
    else:
        value = request.data.get("expected_plan_version") if hasattr(request.data, "get") else None
    serializer = PlanVersionSerializer(data={"expected_plan_version": value})
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data["expected_plan_version"]


@contextmanager
def change_plan(trip, version, *, recalculate=False):
    # Compare and swap as the first statement inside the transaction, including on SQLite.
    with transaction.atomic():
        if version == MAX_VERSION or not Trip.objects.filter(
            pk=trip.pk, user_id=trip.user_id, plan_version=version
        ).update(plan_version=F("plan_version") + 1, updated_at=timezone.now()):
            raise PlanConflict()
        trip.refresh_from_db()
        if recalculate:
            trip.routes_need_recalculation = True
            trip.save(update_fields=["routes_need_recalculation"])
        yield trip


class OwnedTripView(GenericAPIView):
    def get_trip(self):
        return get_object_or_404(Trip, pk=self.kwargs["tid"], user=self.request.user)
