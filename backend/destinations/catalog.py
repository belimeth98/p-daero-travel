"""Approved stored-place projection; this is not a live external search adapter."""
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from integrations.policies import DataUse, ProviderPolicy
from .models import Destination, Favorite

CATEGORIES = {"ATTRACTION": "관광지", "CULTURE": "문화시설", "LEISURE": "레포츠"}
# Basic factual fields only. Photos, descriptions, raw responses and AI export are excluded.
# Evidence: https://www.data.go.kr/data/15101578/openapi.do (reviewed 2026-12-11).
TOURAPI_FIELDS = frozenset({"external_id", "city", "name", "category_code", "address", "latitude", "longitude"})
TOURAPI_POLICY = ProviderPolicy(persist_fields=TOURAPI_FIELDS, display_fields=TOURAPI_FIELDS,
                               calculation_fields=frozenset({"city", "category_code"}))


def catalog_queryset(user=None):
    queryset = Destination.objects.filter(
        provider="TOURAPI", is_active=True, name__isnull=False,
    ).exclude(name="").filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())
    ).filter(Q(city__isnull=True) | Q(city__is_enabled=True, city__country__is_enabled=True))
    if user is not None and user.is_authenticated:
        queryset = queryset.annotate(is_favorite=Exists(
            Favorite.objects.filter(user=user, destination_id=OuterRef("pk"))))
    return queryset.select_related("city", "city__country")


def public_place(place):
    result = {"id": place.pk, "provider": place.provider,
              "country_code": place.city.country_id if place.city_id else None,
              "city_id": place.city_id, "city_name": place.city.name_ko if place.city_id else None,
              "fetched_at": place.fetched_at, "is_favorite": getattr(place, "is_favorite", False),
              "attribution": "한국관광공사 TourAPI",
              "source_url": "https://www.data.go.kr/data/15101578/openapi.do"}
    for field in ("external_id", "name", "category_code", "address", "latitude", "longitude"):
        if TOURAPI_POLICY.allows(field, DataUse.DISPLAY):
            value = getattr(place, field)
            result[field] = str(value) if field in ("latitude", "longitude") and value is not None else value
    return result
