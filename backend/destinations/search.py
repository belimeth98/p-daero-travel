from math import cos, radians

from django.db.models import Case, F, IntegerField, Q, Value, When, Window
from django.db.models.functions import RowNumber
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import TravelProfile
from common.geo import distance_km
from records.models import VisitRecord

from .catalog import CATEGORIES, catalog_queryset, counts_by_category, public_place
from .content import with_display_readiness
from .models import City, Country, Favorite


class DestinationQuery(serializers.Serializer):
    country_code = serializers.RegexField(r"\A[A-Z]{2}\Z", required=False)
    city_id = serializers.IntegerField(min_value=1, max_value=9223372036854775807, required=False)
    category = serializers.ChoiceField(choices=list(CATEGORIES), required=False)
    search = serializers.CharField(max_length=200, required=False, allow_blank=True)
    page = serializers.IntegerField(min_value=1, required=False)
    page_size = serializers.IntegerField(min_value=1, max_value=100, required=False)

    def validate(self, data):
        country = data.get("country_code")
        city_id = data.get("city_id")
        if country:
            get_object_or_404(Country, pk=country, is_enabled=True)
        if city_id:
            city = get_object_or_404(City, pk=city_id, is_enabled=True, country__is_enabled=True)
            if country and city.country_id != country:
                raise serializers.ValidationError({"city_id": "선택한 국가의 도시가 아닙니다."})
        return data


class RecommendationQuery(DestinationQuery):
    limit = serializers.IntegerField(min_value=1, max_value=50, required=False, default=10)


def filters_for(request, serializer_class=DestinationQuery):
    query = serializer_class(data=request.query_params)
    unknown = set(request.query_params) - set(query.fields)
    if unknown:
        raise ValidationError({key: ["지원하지 않는 조회 조건입니다."] for key in sorted(unknown)})
    query.is_valid(raise_exception=True)
    return query.validated_data


def filtered_places(user, data):
    queryset = catalog_queryset(user)
    if data.get("country_code"):
        queryset = queryset.filter(city__country_id=data["country_code"])
    if data.get("city_id"):
        queryset = queryset.filter(city_id=data["city_id"])
    if data.get("category"):
        queryset = queryset.filter(category_code=data["category"])
    if data.get("search"):
        term = data["search"]
        queryset = queryset.filter(Q(name__icontains=term) | Q(address__icontains=term)
                                   | Q(city__name_ko__icontains=term))
    return queryset


class DestinationList(generics.GenericAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        data = filters_for(request)
        queryset = with_display_readiness(filtered_places(request.user, data))
        display_order = [F("display_readiness").desc(), F("display_image").desc(),
                         F("name").asc(), F("id").asc()]
        if data.get("category"):
            queryset = queryset.order_by(*display_order)
        else:
            # Every place with a photo comes before any without one; categories
            # are interleaved inside each of those two groups, before pagination.
            # Name/id tie breakers keep pages stable while the catalog is unchanged.
            category_order = Case(*[
                When(category_code=category, then=Value(index))
                for index, category in enumerate(CATEGORIES)
            ], default=Value(len(CATEGORIES)), output_field=IntegerField())
            queryset = queryset.annotate(
                category_position=Window(
                    expression=RowNumber(), partition_by=[F("display_image"), F("category_code")],
                    order_by=display_order,
                ), category_order=category_order,
            ).order_by("-display_image", "category_position", "category_order", "name", "id")
        return self.get_paginated_response([public_place(place) for place in self.paginate_queryset(queryset)])


class DestinationDetail(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        place = get_object_or_404(catalog_queryset(request.user), pk=pk)
        return Response(public_place(place))


class FavoriteToggle(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request, pk):
        if request.data:
            raise ValidationError({"body": ["본문 없이 요청해 주세요. 사용자는 로그인 세션으로 결정합니다."]})
        place = get_object_or_404(catalog_queryset(request.user), pk=pk)
        Favorite.objects.get_or_create(user=request.user, destination=place)
        return Response({"destination_id": pk, "is_favorite": True})

    def delete(self, request, pk):
        # Allow removing favorites even when a place expires or is deactivated.
        Favorite.objects.filter(user=request.user, destination_id=pk).delete()
        return Response(status=204)


class FavoriteList(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        unknown = set(request.query_params) - {"page", "page_size"}
        if unknown:
            raise ValidationError({key: ["지원하지 않는 조회 조건입니다."] for key in sorted(unknown)})
        favorites = self.paginate_queryset(Favorite.objects.filter(user=request.user))
        available = {place.pk: place for place in catalog_queryset(request.user).filter(
            pk__in=[favorite.destination_id for favorite in favorites])}
        results = []
        for favorite in favorites:
            place = available.get(favorite.destination_id)
            results.append({"destination_id": favorite.destination_id, "created_at": favorite.created_at,
                            "available": place is not None, "destination": public_place(place) if place else None})
        return self.get_paginated_response(results)


class DestinationRecommendations(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        data = filters_for(request, RecommendationQuery)
        visited = VisitRecord.objects.filter(
            trip__user=request.user, destination_id__isnull=False
        ).order_by().values("destination_id")
        candidates = filtered_places(request.user, data).exclude(favorites__user=request.user).exclude(pk__in=visited)
        # 찜하거나 방문한 도시(방문 기록은 장소 연결이 없어도 도시가 있다)가 있으면 그 지역을 먼저 추천한다.
        related_cities = set(Favorite.objects.filter(user=request.user, destination__city_id__isnull=False)
                             .values_list("destination__city_id", flat=True))
        related_cities |= set(VisitRecord.objects.filter(trip__user=request.user).values_list("city_id", flat=True))
        if related_cities and not data.get("city_id") and not data.get("country_code"):
            regional = candidates.filter(city_id__in=related_cities)
            # 같은 지역 후보가 충분하면 그 안에서만, 부족하면 다른 지역으로 채운다.
            if regional.count() >= data["limit"]:
                candidates = regional
        region_bonus = (Case(When(city_id__in=related_cities, then=Value(2)), default=Value(0),
                             output_field=IntegerField()) if related_cities else Value(0, output_field=IntegerField()))
        # Use distinct catalog entries, never private labels or free-text notes.
        visit_counts = counts_by_category(catalog_queryset().filter(pk__in=visited))
        category_counts = counts_by_category(catalog_queryset().filter(favorites__user=request.user))
        preferred = TravelProfile.objects.filter(user=request.user).values_list("preferred_categories", flat=True).first() or []
        preferred = {category for category in preferred if category in CATEGORIES}
        scores = {category: category_counts.get(category, 0) + min(visit_counts.get(category, 0), 3)
                  + (3 if category in preferred else 0)
                  for category in CATEGORIES}
        ranking = Case(*[When(category_code=category, then=Value(score))
                         for category, score in scores.items()], default=Value(0), output_field=IntegerField())
        # 점수가 같으면 소개·사진이 준비된 장소를 먼저 보여 '소개 준비 중' 장소가 앞서지 않게 한다.
        # 공개 점수(score)는 유형 기준 그대로 두고, 같은 지역 가산점은 정렬에만 쓴다.
        places = with_display_readiness(candidates).annotate(
            recommendation_score=ranking, sort_score=ranking + region_bonus,
        ).order_by("-sort_score", "-display_readiness", "name", "id")[:data["limit"]]
        results = []
        for place in places:
            personalized = place.recommendation_score > 0 or place.city_id in related_cities
            result = public_place(place)
            reasons = []
            if place.category_code in preferred:
                reasons.append("여행 설정에서 선택한 선호 관광 유형이에요.")
            favorite_count = category_counts.get(place.category_code, 0)
            if favorite_count:
                reasons.append(f"찜한 관광지 중 같은 유형이 {favorite_count}개 있어요.")
            if visit_count := visit_counts.get(place.category_code):
                reasons.append(f"직접 방문한 장소 중 같은 유형이 {visit_count}곳 있어요.")
            if place.city_id in related_cities:
                # 유형 이유 뒤에 지역 이유를 붙여, 왜 이 지역 장소인지 함께 알려 준다.
                reasons.append(f"찜하거나 방문한 {place.city.name_ko} 지역의 장소예요.")
            result.update(score=place.recommendation_score,
                          reasons=reasons or ["선택한 지역과 검색 조건에 맞는 관광지예요."],
                          personalized=personalized)
            results.append(result)
        return Response({"results": results, "count": len(results)}, headers={"Cache-Control": "private, no-store"})


class DestinationNearby(APIView):
    """Places close to one catalog place, nearest first. Distances are computed here; nothing is stored."""
    permission_classes = [AllowAny]
    RADIUS_KM = 5
    LIMIT = 6

    def get(self, request, pk):
        place = get_object_or_404(catalog_queryset(request.user), pk=pk)
        if place.latitude is None or place.longitude is None:
            return Response({"results": [], "count": 0})
        origin = (float(place.latitude), float(place.longitude))
        lat_span = self.RADIUS_KM / 111
        lon_span = self.RADIUS_KM / (111 * max(cos(radians(origin[0])), 0.2))
        rows = catalog_queryset(request.user).exclude(pk=pk).filter(
            latitude__range=(origin[0] - lat_span, origin[0] + lat_span),
            longitude__range=(origin[1] - lon_span, origin[1] + lon_span))
        found = []
        for other in rows[:400]:
            km = distance_km(origin, (float(other.latitude), float(other.longitude)))
            if km <= self.RADIUS_KM:
                found.append((km, other.pk, other))
        found.sort(key=lambda row: row[:2])
        results = [{**public_place(other), "distance_m": round(km * 1000)} for km, _, other in found[:self.LIMIT]]
        return Response({"results": results, "count": len(results)})
