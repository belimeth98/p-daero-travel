"""Approved stored-place projection; this is not a live external search adapter."""
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

from integrations.policies import DENY_ALL, DataUse, ProviderPolicy
from .models import Destination, Favorite
from .content import public_content

CATEGORIES = {"ATTRACTION": "관광지", "CULTURE": "문화시설", "LEISURE": "레포츠", "FOOD": "음식점"}
# Core factual fields only. Reviewed media has a separate policy in content.py; raw/AI export stays excluded.
CATALOG_FIELDS = frozenset({"external_id", "city", "name", "category_code", "address", "latitude", "longitude"})
CATALOG_POLICY = ProviderPolicy(persist_fields=CATALOG_FIELDS, display_fields=CATALOG_FIELDS,
                                calculation_fields=frozenset({"city", "category_code"}))
SOURCES = {
    "OFFICIAL": ("업체·관광청 공식 안내", ""),
    "WIKIDATA": ("Wikidata · CC0", "https://www.wikidata.org/wiki/"),
    "TOURAPI": ("한국관광공사 TourAPI", "https://www.data.go.kr/data/15101578/openapi.do"),
    "KR_TOURIST_SITE": ("지방자치단체 · 전국관광지정보표준데이터", "https://www.data.go.kr/data/15021141/standard.do"),
    "KR_MUSEUM": ("지방자치단체 · 전국박물관미술관정보표준데이터", "https://www.data.go.kr/data/15017323/standard.do"),
}


def catalog_policy(provider):
    return CATALOG_POLICY if provider in SOURCES else DENY_ALL


TOURAPI_POLICY = catalog_policy("TOURAPI")
# Explicit factual menu/fee metadata only; descriptions, images and AI export remain excluded.
DETAIL_FIELDS = frozenset({"menu_info", "price_info", "price_source_url", "price_checked_at", "website_url"})
# Prices stay stored but are no longer served.
PRICE_FIELDS = frozenset({"price_info", "price_source_url", "price_checked_at"})
DETAIL_POLICIES = {
    "OFFICIAL": ProviderPolicy(persist_fields=DETAIL_FIELDS, display_fields=DETAIL_FIELDS),
    "TOURAPI": ProviderPolicy(persist_fields=DETAIL_FIELDS, display_fields=DETAIL_FIELDS),
    "WIKIDATA": ProviderPolicy(persist_fields=frozenset({"website_url"}),
                               display_fields=frozenset({"website_url"})),
}


def catalog_queryset(user=None):
    queryset = Destination.objects.filter(
        provider__in=tuple(SOURCES), is_active=True, name__isnull=False,
    ).exclude(name="").filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())
    ).filter(Q(city__isnull=True) | Q(city__is_enabled=True, city__country__is_enabled=True))
    if user is not None and user.is_authenticated:
        queryset = queryset.annotate(is_favorite=Exists(
            Favorite.objects.filter(user=user, destination_id=OuterRef("pk"))))
    return queryset.select_related("city", "city__country", "content")


def counts_by_category(places):
    groups = places.filter(category_code__in=CATEGORIES).values("category_code").annotate(
        total=Count("pk", distinct=True)).order_by("category_code")
    return {row["category_code"]: row["total"] for row in groups}


def public_place(place):
    attribution, url = SOURCES[place.provider]
    if place.provider == "OFFICIAL":
        url = place.website_url
    if place.provider == "WIKIDATA" and place.external_id.startswith("Q") and place.external_id[1:].isdigit():
        url += place.external_id
    result = {"id": place.pk, "provider": place.provider,
              "country_code": place.city.country_id if place.city_id else None,
              "city_id": place.city_id, "city_name": place.city.name_ko if place.city_id else None,
              "fetched_at": place.fetched_at, "is_favorite": getattr(place, "is_favorite", False),
              "attribution": attribution, "source_url": url}
    for field in ("external_id", "name", "category_code", "address", "latitude", "longitude"):
        if catalog_policy(place.provider).allows(field, DataUse.DISPLAY):
            value = getattr(place, field)
            result[field] = str(value) if field in ("latitude", "longitude") and value is not None else value
    detail_policy = DETAIL_POLICIES.get(place.details_provider, DENY_ALL)
    for field in sorted(DETAIL_FIELDS - PRICE_FIELDS):
        result[field] = getattr(place, field) if detail_policy.allows(field, DataUse.DISPLAY) else None
    result.update(public_content(place))
    return result
