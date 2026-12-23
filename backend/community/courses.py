"""Publish a fixed selection of plan fields and import it as a new private draft."""
import hashlib
import json
from itertools import groupby

from django.db import transaction
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from destinations.catalog import catalog_queryset
from records.views import PrivateView
from trips.itineraries import ItinerarySerializer
from trips.models import Itinerary, Trip
from trips.scheduling import validate_schedule
from trips.serializers import TripSerializer
from trips.versioning import MAX_VERSION, PlanConflict
from .models import CourseCopy, Post, SharedCourse, SharedCourseItem
from .serializers import public_avatar_url
from .views import CommunityView


def published():
    return SharedCourse.objects.filter(
        post__visibility=Post.Visibility.PUBLIC, source_trip__isnull=False, post__author__is_active=True,
        post__author_id=F("source_trip__user_id"),
    ).select_related("post__author")


def source_id(trip):
    return published().filter(copies__trip=trip).values_list("pk", flat=True).first()


class SnapshotItem(serializers.ModelSerializer):
    city_name = serializers.CharField(source="city.name_ko")
    country_code = serializers.CharField(source="city.country_id")

    class Meta:
        model = SharedCourseItem
        fields = ("title", "kind", "city_id", "city_name", "country_code", "destination_id", "timezone",
                  "day_index", "end_day_index", "sort_order", "local_start_time", "local_end_time")


class CourseCard(serializers.ModelSerializer):
    author_id = serializers.IntegerField(source="post.author_id")
    title = serializers.CharField(source="post.title")
    body = serializers.CharField(source="post.body")
    author_nickname = serializers.CharField(source="post.author.nickname")
    visibility = serializers.CharField(source="post.visibility")
    author_avatar_url = serializers.SerializerMethodField()
    place_count = serializers.SerializerMethodField()

    def get_place_count(self, course):
        return len(course.items.all())

    def get_author_avatar_url(self, course):
        return public_avatar_url(course.post.author)

    class Meta:
        model = SharedCourse
        fields = ("id", "post_id", "title", "body", "author_id", "author_nickname", "author_avatar_url", "visibility",
                  "duration_days", "place_count", "published_at", "version")


def checked_items(course):
    items = list(course.items.select_related("city__country"))
    allowed = catalog_queryset().in_bulk({row.destination_id for row in items if row.destination_id})
    can_copy = bool(items)
    for row in items:
        if not row.city.is_enabled or not row.city.country.is_enabled:
            can_copy = False
        place = allowed.get(row.destination_id)
        if row.destination_id and (not place or place.city_id != row.city_id):
            # Redact only this response. Keep the published snapshot and previous imports intact.
            row.title = "현재 제공되지 않는 관광지"
            row.destination_id = None
            can_copy = False
    return items, can_copy


def detail(course):
    items, can_copy = checked_items(course)
    return {**CourseCard(course).data, "source_course_id": source_id(course.source_trip_id),
            "can_copy": can_copy, "items": SnapshotItem(items, many=True).data}


def candidates(trip):
    plans = list(trip.itineraries.filter(
        kind__in=[Itinerary.Kind.VISIT, Itinerary.Kind.ACTIVITY],
        city__is_enabled=True, city__country__is_enabled=True,
    ).exclude(status=Itinerary.Status.CANCELLED).select_related("city"))
    allowed = catalog_queryset().in_bulk({p.destination_id for p in plans if p.destination_id})
    for plan in plans:
        place = allowed.get(plan.destination_id)
        if plan.destination_id and (not place or place.city_id != plan.city_id):
            continue
        # Keep free-form private schedule titles out of the public projection.
        yield plan.pk, SharedCourseItem(
            city=plan.city, destination=place, title=place.name if place else plan.get_kind_display() + " 일정",
            kind=plan.kind, day_index=plan.day_index, end_day_index=plan.end_day_index, sort_order=plan.sort_order,
            local_start_time=plan.local_start_time, local_end_time=plan.local_end_time, timezone=plan.city.timezone,
        )


class Preview(PrivateView):
    def get(self, request, tid):
        trip = self.get_trip()
        return Response({"duration_days": trip.duration_days, "plan_version": trip.plan_version,
                         "items": [dict(SnapshotItem(row).data, itinerary_id=pk) for pk, row in candidates(trip)]})


class Publish(serializers.Serializer):
    trip_id = serializers.IntegerField(min_value=1, max_value=MAX_VERSION)
    title = serializers.CharField(max_length=150)
    body = serializers.CharField(max_length=5000)
    visibility = serializers.ChoiceField(choices=["PUBLIC", "PRIVATE"], default="PUBLIC")
    expected_plan_version = serializers.IntegerField(min_value=1, max_value=MAX_VERSION, required=False)
    itinerary_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), allow_empty=False, required=False)


class BrowseQuery(serializers.Serializer):
    author_id = serializers.IntegerField(min_value=1, max_value=MAX_VERSION, required=False)
    city_id = serializers.IntegerField(min_value=1, max_value=MAX_VERSION, required=False)
    country_code = serializers.CharField(max_length=2, required=False)
    search = serializers.CharField(max_length=200, allow_blank=True, required=False)
    sort = serializers.ChoiceField(choices=["recent", "oldest", "popular"], default="recent")


class Courses(CommunityView, generics.ListAPIView):
    serializer_class = CourseCard

    def get_queryset(self):
        query = BrowseQuery(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        args = query.validated_data
        rows = published().prefetch_related("items")
        if author := args.get("author_id"):
            rows = rows.filter(post__author_id=author)
        if term := args.get("search"):
            rows = rows.filter(Q(post__title__icontains=term) | Q(post__body__icontains=term)
                               | Q(items__city__name_ko__icontains=term))
        region = {}
        if city := args.get("city_id"):
            region["items__city_id"] = city
        if country := args.get("country_code"):
            region["items__city__country_id"] = country.upper()
        rows = rows.filter(**region).distinct()
        if args["sort"] == "popular":
            return rows.annotate(users=Count("copies__user", distinct=True)).order_by("-users", "-pk")
        return rows.order_by("pk" if args["sort"] == "oldest" else "-pk")

    @transaction.atomic
    def post(self, request):
        form = Publish(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        trip = get_object_or_404(Trip.objects.select_for_update(), pk=data["trip_id"], user=request.user)
        if data.get("expected_plan_version", trip.plan_version) != trip.plan_version:
            raise PlanConflict()
        rows = dict(candidates(trip))
        ids = data.get("itinerary_ids", list(rows))
        selected = set(ids)
        if not ids or len(selected) != len(ids) or not selected.issubset(rows):
            raise serializers.ValidationError({"itinerary_ids": "공유할 방문·활동 일정을 다시 선택해 주세요."})
        post = Post.objects.create(author=request.user, board_type=Post.Board.REVIEW,
                                   title=data["title"], body=data["body"], visibility=data["visibility"])
        course = SharedCourse.objects.create(post=post, source_trip=trip, duration_days=trip.duration_days)
        items = [row for pk, row in rows.items() if pk in selected]
        for _, group in groupby(items, lambda row: row.day_index):
            for index, row in enumerate(group, 1):
                row.course = course
                row.sort_order = index
        SharedCourseItem.objects.bulk_create(items)
        return Response(detail(course), status=201)


class CourseDetail(CommunityView, generics.GenericAPIView):
    def get(self, request, pk):
        return Response(detail(get_object_or_404(published(), pk=pk)))


class ImportOptions(serializers.Serializer):
    copy_request_key = serializers.UUIDField()
    title = serializers.CharField(max_length=150, required=False)
    start_date = serializers.DateField(required=False, allow_null=True, default=None)
    party_size = serializers.IntegerField(min_value=1, max_value=2147483647, default=1)
    base_currency_code = serializers.CharField(max_length=3, default="KRW")


def import_plan(course, options, user):
    items, can_copy = checked_items(course)
    if not can_copy:
        raise serializers.ValidationError("현재 가져올 수 없는 일정이 있어요. 코스를 다시 확인해 주세요.")
    # Preserve a return to the same city after a stay elsewhere.
    visits = [(city, list(group)) for city, group in groupby(items, lambda row: row.city_id)]
    form = TripSerializer(data={
        "title": options.get("title", course.post.title[:150]), "duration_days": course.duration_days,
        "city_ids": [city for city, _ in visits], "start_date": options["start_date"],
        "base_currency_code": options["base_currency_code"], "party_size": options["party_size"],
    })
    form.is_valid(raise_exception=True)
    trip = form.save(user=user, routes_need_recalculation=True)
    for city, (_, group) in zip(trip.cities.all(), visits, strict=True):
        for row in group:
            payload = {field: getattr(row, field) for field in (
                "city_id", "destination_id", "title", "kind", "day_index", "end_day_index",
                "sort_order", "local_start_time", "local_end_time",
            )}
            plan = ItinerarySerializer(data={**payload, "trip_city_id": city.pk}, context={"trip": trip})
            plan.is_valid(raise_exception=True)
            plan.save(trip=trip)
    return trip


class CopyCourse(CommunityView, generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ImportOptions

    @transaction.atomic
    def post(self, request, pk):
        form = ImportOptions(data=request.data)
        form.is_valid(raise_exception=True)
        options = form.validated_data
        if set(request.data) - set(form.fields):
            raise serializers.ValidationError("지원하지 않는 복제 조건이에요.")
        key = options.pop("copy_request_key")
        digest = hashlib.sha256(json.dumps([pk, options], sort_keys=True, default=str).encode()).hexdigest()
        # First statement is a write to serialize retries on SQLite and recheck publication.
        if not SharedCourse.objects.filter(pk=pk, source_trip__isnull=False,
                                            post__visibility=Post.Visibility.PUBLIC).update(version=F("version")):
            raise NotFound()
        course = get_object_or_404(published(), pk=pk)
        if course.post.author_id == request.user.pk:
            raise serializers.ValidationError("내가 공유한 코스는 내 여행으로 가져올 수 없어요.")
        previous = CourseCopy.objects.select_related("trip").filter(user=request.user, request_key=key).first()
        if previous:
            if previous.fingerprint != digest:
                raise PlanConflict("다른 복제 요청에 사용한 키입니다.")
            trip = previous.trip
        else:
            trip = import_plan(course, options, request.user)
            CourseCopy.objects.create(trip=trip, course=course, version=course.version, user=request.user,
                                      request_key=key, fingerprint=digest)
        return Response({**TripSerializer(trip).data, "source_course_id": pk,
                         "validation": validate_schedule(trip.itineraries.all())}, status=200 if previous else 201)
