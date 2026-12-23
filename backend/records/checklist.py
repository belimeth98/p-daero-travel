import json

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.functional import cached_property
from rest_framework import generics, serializers
from rest_framework.response import Response

from community.courses import source_id
from integrations.adapters.domestic.common import AdapterFailure
from integrations.adapters.shared.chat import ChatProviderNotConfigured, GmsResponsesAdapter
from trips.models import Trip
from .models import ChecklistItem
from .packing import SEASON_ITEMS, SEASON_NAMES, activity_labels, season_for, similar_keys
from .views import PrivateView


class Item(serializers.ModelSerializer):
    class Meta:
        model = ChecklistItem
        fields = ("id", "label", "is_done", "sort_order", "source")
        read_only_fields = ("id", "source")

    def validate_label(self, value):
        existing = self.context["trip"].checklist.filter(normalized=ChecklistItem.key(value))
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise serializers.ValidationError("이미 목록에 있는 준비물이에요.")
        return value


def next_order(trip):
    return (trip.checklist.aggregate(last=Max("sort_order"))["last"] or 0) + 1


class Checklist(PrivateView):
    serializer_class = Item
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    @cached_property
    def trip(self):
        return self.get_trip()

    def get_queryset(self):
        return self.trip.checklist.all()

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "trip": self.trip}

    def perform_create(self, serializer):
        order = serializer.validated_data.get("sort_order") or next_order(self.trip)
        self.save_item(serializer, trip=self.trip, sort_order=order)

    def perform_update(self, serializer):
        self.save_item(serializer)

    def save_item(self, serializer, **kwargs):
        try:
            with transaction.atomic():
                serializer.save(**kwargs)
        except IntegrityError:
            raise serializers.ValidationError({"label": "이미 목록에 있는 준비물이에요."}) from None


class ListItems(Checklist, generics.ListCreateAPIView):
    pass


class EditItem(Checklist, generics.RetrieveUpdateDestroyAPIView):
    pass


class Summary(PrivateView):
    def get(self, request, tid):
        trip = self.get_trip()
        items = list(trip.checklist.all())
        total = len(items)
        pending = [item for item in items if not item.is_done]
        done = total - len(pending)
        days = (trip.start_date - timezone.localdate()).days if trip.start_date else None
        reminder = bool(pending and days is not None and days >= 0
                        and trip.status in (Trip.Status.DRAFT, Trip.Status.PLANNED))
        return Response({"title": trip.title, "total": total, "done": done,
                         "progress": round(done / total * 100, 1) if total else 0,
                         "pending_items": Item(pending, many=True).data, "departure_date": trip.start_date,
                         "days_left": days, "reminder": reminder, "source_course_id": source_id(trip)})


class Proposal(serializers.Serializer):
    label = serializers.CharField(max_length=150)
    sort_order = serializers.IntegerField(min_value=1, max_value=2147483647, required=False)
    source = serializers.ChoiceField(choices=["MANUAL", "AI", "BASIC"], default="MANUAL")


class Selection(serializers.Serializer):
    items = Proposal(many=True, allow_empty=False, max_length=50)


class BulkAdd(PrivateView):
    @transaction.atomic
    def post(self, request, tid):
        trip = self.get_trip()
        form = Selection(data=request.data)
        form.is_valid(raise_exception=True)
        created, duplicates = [], []
        order = next_order(trip)
        taken = set().union(*(similar_keys(label) for label in trip.checklist.values_list("label", flat=True)))
        for row in form.validated_data["items"]:
            row.setdefault("sort_order", order)
            if similar_keys(row["label"]) <= taken:
                # '신분증'과 '여권 대신 신분증'처럼 뜻이 같은 항목은 중복으로 본다.
                duplicates.append(row["label"])
                continue
            taken |= similar_keys(row["label"])
            item, added = trip.checklist.get_or_create(normalized=ChecklistItem.key(row["label"]), defaults=row)
            if added:
                created.append(item)
                order += 1
            else:
                duplicates.append(row["label"])
        return Response({"items": Item(created, many=True).data, "duplicates": duplicates}, status=201)


class Preferences(serializers.Serializer):
    activities = serializers.ListField(child=serializers.ChoiceField(
        choices=["WALK", "WATER", "OUTDOOR", "WORK"]), default=list, max_length=4)
    use_ai = serializers.BooleanField(default=False)


def ai_labels(context):
    # Opt-in only. No names, dates, user notes, coordinates or provider content.
    try:
        reply = GmsResponsesAdapter.from_environment().reply([
            {"role": "system", "content": '여행 준비물 이름만 한국어로 10개 이하 추천하세요. season은 출발 시기의 현지 계절이므로 '
             '그 계절에 맞지 않는 준비물(예: 겨울의 수영복·선크림)은 제외하고, 뜻이 같은 항목을 두 번 쓰지 마세요. '
             '개인정보, 입국 규정, 의약품 조언은 제외하고 {"items":["이름"]} JSON만 반환하세요.'},
            {"role": "user", "content": json.dumps(context)},
        ])
        names = json.loads(reply)["items"]
        if isinstance(names, list):
            return [s.strip() for s in names[:10] if isinstance(s, str) and 0 < len(s.strip()) <= 150
                    and s.isprintable() and "://" not in s]
    except (ChatProviderNotConfigured, AdapterFailure, KeyError, TypeError, ValueError, OSError):
        pass
    return []


class Recommendations(PrivateView):
    def post(self, request, tid):
        trip = self.get_trip()
        form = Preferences(data=request.data)
        form.is_valid(raise_exception=True)
        activities = form.validated_data["activities"]
        countries = sorted(set(trip.cities.values_list("city__country_id", flat=True)))
        abroad = [code for code in countries if code != "KR"]
        basic = ["신분증", "휴대폰 충전기", "결제 수단"]
        if trip.duration_days > 1:
            basic.extend(["세면도구", "갈아입을 옷"])
        if abroad:
            basic.extend(["여권 유효기간 확인", "멀티 어댑터", "로밍 또는 유심 준비"])
            basic.extend(f"{code} 비자·입국 요건 확인" for code in abroad)
        # 계절은 출발 월과 첫 방문 도시의 나라로 정한다. 출발일이 없으면 계절 항목은 넣지 않는다.
        first = trip.cities.order_by("visit_order").values_list("city__country_id", flat=True).first()
        season = season_for(trip.start_date.month if trip.start_date else None, first)
        basic.extend(SEASON_ITEMS.get(season, []))
        extra, notes = activity_labels(activities, season)
        basic.extend(extra)
        ai = ai_labels({"days": trip.duration_days, "countries": countries, "activities": activities,
                        **({"season": SEASON_NAMES[season]} if season else {})}) if form.validated_data["use_ai"] else []
        # 이미 목록에 있는 항목과 뜻이 같은 항목은 제안하지 않는다(정확히 같은 글자가 아니어도).
        seen = set().union(*(similar_keys(label) for label in trip.checklist.values_list("label", flat=True)))
        items = []
        for source, labels in (("BASIC", basic), ("AI", ai)):
            for label in labels:
                keys = similar_keys(label)
                if not keys <= seen:
                    items.append({"label": label, "source": source})
                    seen |= keys
        return Response({"items": items, "ai_available": bool(ai), "international": bool(abroad),
                         "season": SEASON_NAMES.get(season), "notes": notes})
