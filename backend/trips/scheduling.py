from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import serializers

from .models import Itinerary


TIMING_FIELDS = (
    "day_index", "end_day_index", "local_start_time", "local_end_time", "start_timezone", "end_timezone",
    "start_utc_offset_minutes", "end_utc_offset_minutes",
)


DEFAULT_VISIT_LENGTH = timedelta(hours=1)


def default_end_time(start):
    """One hour after a local start time, capped at the end of the same day."""
    end = datetime.combine(date(2000, 1, 1), start) + DEFAULT_VISIT_LENGTH
    return end.time() if end.date() == date(2000, 1, 1) else time(23, 59)


def day_date(trip, day_index):
    if trip.start_date is not None:
        return trip.start_date + timedelta(days=day_index - 1)
    return None


def to_utc(date, time, zone_name, offset, *, endpoint):
    if date is None or time is None:
        return None
    naive = datetime.combine(date, time)
    try:
        zone = ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise serializers.ValidationError({f"{endpoint}_timezone": "유효한 IANA 시간대를 사용해 주세요."}) from exc
    candidates = {}
    try:
        for fold in (0, 1):
            local = naive.replace(tzinfo=zone, fold=fold)
            utc = local.astimezone(UTC)
            if utc.astimezone(zone).replace(tzinfo=None) == naive:
                candidates[local.utcoffset()] = utc
    except OverflowError as exc:
        raise serializers.ValidationError({f"local_{endpoint}_time": "UTC로 표현할 수 없는 시각이에요."}) from exc
    if not candidates:
        raise serializers.ValidationError({f"local_{endpoint}_time": "시간대 변경으로 존재하지 않는 현지 시각이에요."})
    if offset is not None:
        instant = candidates.get(timedelta(minutes=offset))
        if instant is None:
            raise serializers.ValidationError({f"{endpoint}_utc_offset_minutes": "해당 현지 시각에 유효한 UTC 오프셋을 선택해 주세요."})
        return instant
    if len(candidates) != 1:
        offsets = ", ".join(str(int(value.total_seconds() // 60)) for value in sorted(candidates))
        raise serializers.ValidationError({
            f"{endpoint}_utc_offset_minutes": f"두 번 나타나는 시각이에요. UTC 오프셋(분) {offsets} 중 하나를 보내 주세요."
        })
    return next(iter(candidates.values()))


def resolve_times(trip, values, *, flight):
    start_day, end_day = values["day_index"], values["end_day_index"]
    if start_day > trip.duration_days or end_day > trip.duration_days:
        field = "day_index" if start_day > trip.duration_days else "end_day_index"
        raise serializers.ValidationError({field: "여행 기간 안의 일차를 선택해 주세요."})
    if not flight and end_day < start_day:
        raise serializers.ValidationError({"end_day_index": "종료 일차는 시작 일차보다 빠를 수 없어요."})
    start = to_utc(day_date(trip, start_day), values["local_start_time"], values["start_timezone"],
                   values["start_utc_offset_minutes"], endpoint="start")
    end = to_utc(day_date(trip, end_day), values["local_end_time"], values["end_timezone"],
                 values["end_utc_offset_minutes"], endpoint="end")
    if start is None or end is None:
        return {"start_at": None, "end_at": None}
    if end < start or (flight and end == start):
        raise serializers.ValidationError({"local_end_time": "실제 종료 시각이 시작 시각보다 빠르거나 같아요."
                                           if flight else "실제 종료 시각이 시작 시각보다 빨라요."})
    return {"start_at": start, "end_at": end}


def validate_schedule(itineraries):
    active = [item for item in itineraries if item.status != Itinerary.Status.CANCELLED]
    timed = sorted((item for item in active if item.start_at is not None), key=lambda item: (item.start_at, item.pk))
    conflicts = []
    ongoing = []
    for item in timed:
        ongoing = [earlier for earlier in ongoing if earlier.end_at > item.start_at]
        if item.start_at == item.end_at:
            continue
        conflicts.extend({"code": "TIME_OVERLAP", "itinerary_ids": [earlier.pk, item.pk]} for earlier in ongoing)
        ongoing.append(item)
    warnings = [{"code": "TIME_UNVERIFIED", "itinerary_id": item.pk} for item in active if item.start_at is None]
    warnings.extend({"code": code} for code in ("OPENING_HOURS_UNVERIFIED", "TRAVEL_TIME_UNVERIFIED") if active)
    return {"conflicts": conflicts, "warnings": warnings}
