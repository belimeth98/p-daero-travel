"""Member challenges. Participation never implies completion."""
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.timezone import now as current_time
from rest_framework import generics, serializers
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from destinations.models import Country
from .models import Challenge, ChallengeParticipation
from .social import MemberAction
from .views import CommunityView


class HasParticipants(APIException):
    status_code = 409
    api_error = ("CHALLENGE_LOCKED", "참여자가 있어 챌린지 조건을 변경하거나 삭제할 수 없어요.")


def state(challenge, now):
    today = timezone.localdate(now, ZoneInfo(challenge.timezone))
    if today < challenge.start_date:
        return "UPCOMING"
    if today > challenge.end_date:
        return "CLOSED"
    return "ACTIVE"


def challenges(user):
    return Challenge.objects.filter(creator__is_active=True).select_related("creator", "country").annotate(
        participant_count=Count("participations", filter=Q(participations__user__is_active=True)),
        joined=Exists(ChallengeParticipation.objects.filter(challenge_id=OuterRef("pk"), user=user)),
    ).order_by("-created_at", "-pk")


class ChallengeData(serializers.ModelSerializer):
    creator_id = serializers.IntegerField(read_only=True)
    creator_nickname = serializers.CharField(source="creator.nickname", read_only=True)
    country_code = serializers.PrimaryKeyRelatedField(source="country", queryset=Country.objects.filter(is_enabled=True),
                                                      required=False, allow_null=True)
    country_name = serializers.CharField(source="country.name_ko", read_only=True, allow_null=True)
    participant_count = serializers.IntegerField(read_only=True)
    joined = serializers.BooleanField(read_only=True)
    status = serializers.SerializerMethodField()
    is_creator = serializers.SerializerMethodField()

    class Meta:
        model = Challenge
        fields = ("id", "title", "description", "creator_id", "creator_nickname", "start_date", "end_date",
                  "timezone", "country_code", "country_name", "goal_type", "target_count", "status",
                  "joined", "is_creator", "participant_count")
        extra_kwargs = {"description": {"max_length": 3000}}

    def get_status(self, challenge):
        return state(challenge, self.context["now"])

    def get_is_creator(self, challenge):
        return self.context["request"].user.pk == challenge.creator_id

    def validate(self, attrs):
        writable = {name for name, field in self.fields.items() if not field.read_only}
        if not attrs or set(self.initial_data) - writable:
            raise serializers.ValidationError("변경할 수 있는 항목만 입력해 주세요.")
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if end < start:
            raise serializers.ValidationError({"end_date": "종료일은 시작일보다 빠를 수 없어요."})
        if not self.instance or {"start_date", "end_date", "timezone"} & attrs.keys():
            zone = attrs.get("timezone", getattr(self.instance, "timezone", "Asia/Seoul"))
            if end < timezone.localdate(self.context["now"], ZoneInfo(zone)):
                raise serializers.ValidationError({"end_date": "종료일은 오늘 이후로 선택해 주세요."})
        return attrs


class ChallengeBase(CommunityView, generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ChallengeData

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "now": self.now}

    def initial(self, *args, **kwargs):
        super().initial(*args, **kwargs)
        self.now = current_time()

    def detail(self, pk, status=200):
        row = get_object_or_404(challenges(self.request.user), pk=pk)
        return Response(self.get_serializer(row).data, status=status)


class ChallengeList(ChallengeBase, generics.ListAPIView):
    def get_queryset(self):
        rows = challenges(self.request.user)
        status = self.request.query_params.get("status")
        if status == "JOINED":
            return rows.filter(joined=True)
        if status == "MINE":
            return rows.filter(creator=self.request.user)
        if status:
            if status not in ("UPCOMING", "ACTIVE", "CLOSED"):
                raise serializers.ValidationError({"status": "지원하지 않는 상태입니다."})
            # Boundaries are in each challenge's local time, including on SQLite.
            conditions = Q(pk__in=[])
            for zone in Challenge.objects.order_by().values_list("timezone", flat=True).distinct():
                today = timezone.localdate(self.now, ZoneInfo(zone))
                period = {"UPCOMING": Q(start_date__gt=today), "CLOSED": Q(end_date__lt=today),
                          "ACTIVE": Q(start_date__lte=today, end_date__gte=today)}[status]
                conditions |= Q(timezone=zone) & period
            rows = rows.filter(conditions)
        return rows

    def post(self, request):
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        return self.detail(form.save(creator=request.user).pk, 201)


def locked(pk):
    # An initial write obtains SQLite's writer lock before checking the participation count.
    Challenge.objects.filter(pk=pk).update(target_count=F("target_count"))
    return get_object_or_404(Challenge, creator__is_active=True, pk=pk)


class ChallengeDetail(ChallengeBase):
    def get(self, request, pk):
        return self.detail(pk)

    def owned(self, pk):
        row = locked(pk)
        if row.creator_id != self.request.user.pk:
            raise PermissionDenied()
        return row

    @transaction.atomic
    def patch(self, request, pk):
        row = self.owned(pk)
        form = self.get_serializer(row, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        changes = {key for key, value in form.validated_data.items() if value != getattr(row, key)}
        if changes - {"title", "description"} and row.participations.filter(user__is_active=True).exists():
            raise HasParticipants()
        form.save()
        return self.detail(pk)

    @transaction.atomic
    def delete(self, request, pk):
        row = self.owned(pk)
        if row.participations.filter(user__is_active=True).exists():
            raise HasParticipants()
        row.delete()
        return Response(status=204)


class Participation(MemberAction):
    @transaction.atomic
    def put(self, request, pk):
        row = locked(pk)
        if state(row, current_time()) != "ACTIVE":
            raise serializers.ValidationError("챌린지 기간에만 참여할 수 있어요.")
        participation, _ = row.participations.get_or_create(user=request.user)
        return Response({"joined": True, "joined_at": participation.joined_at,
                         "participant_count": row.participations.filter(user__is_active=True).count()})

    @transaction.atomic
    def delete(self, request, pk):
        locked(pk).participations.filter(user=request.user).delete()
        return Response(status=204)
