from datetime import datetime, time
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer
from trips.airport_buffers import ARRIVAL_BUFFER_MINUTES, DEPARTURE_BUFFER_MINUTES, MAX_BUFFER_MINUTES


class ProposalSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


Day = Annotated[int, Field(strict=True, ge=1, le=2147483647)]
RecordID = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
Budget = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=4)]
Offset = Annotated[int, Field(strict=True, ge=-840, le=840)]


class ManualPlace(ProposalSchema):
    name: str = Field(min_length=1, max_length=120)
    city_id: RecordID
    source: Literal["LLM_UNVERIFIED"] = "LLM_UNVERIFIED"
    day_index: Day | None = None
    meal: Literal["BREAKFAST", "LUNCH", "DINNER"] | None = None
    google_place_id: Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{1,255}$')] | None = None
    kakao_place_id: Annotated[str, Field(pattern=r'^\d{1,32}$')] | None = None
    location_confirmed: bool = False

    @model_serializer(mode='wrap')
    def serialize_reference(self, handler):
        values = handler(self)
        if not self.google_place_id:
            values.pop('google_place_id', None)
        if not self.kakao_place_id:
            values.pop('kakao_place_id', None)
        if not self.location_confirmed:
            values.pop('location_confirmed', None)
        return values

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = " ".join(value.split())
        if not value:
            raise ValueError("place name required")
        return value


class DayHint(ProposalSchema):
    destination_id: RecordID
    day_index: Day
    meal: Literal["BREAKFAST", "LUNCH", "DINNER"] | None = None


class Constraints(ProposalSchema):
    arrival_buffer_minutes: int = Field(default=ARRIVAL_BUFFER_MINUTES, strict=True, ge=0, le=MAX_BUFFER_MINUTES)
    departure_buffer_minutes: int = Field(default=DEPARTURE_BUFFER_MINUTES, strict=True, ge=0, le=MAX_BUFFER_MINUTES)
    from_day_index: Day = 1
    budget: Budget | None = None
    required_destination_ids: list[RecordID] = Field(default_factory=list, max_length=12)
    manual_places: list[ManualPlace] = Field(default_factory=list, max_length=12)
    pace: Literal["RELAXED", "BALANCED", "ACTIVE"] = "BALANCED"
    preferred_categories: list[Literal["ATTRACTION", "CULTURE", "LEISURE", "FOOD"]] = Field(default_factory=list, max_length=4)
    not_before: datetime | None = None
    day_hints: list[DayHint] = Field(default_factory=list, max_length=12)
    minimize_walking: bool = False
    # 사용자가 일찍 마무리하고 싶다고 한 일차. 새로 배치하는 일정이 EARLY_END_BY 안에 끝나야 한다.
    early_end_days: list[Day] = Field(default_factory=list, max_length=31)
    # 사용자가 요청한 끼니. 음식점을 넣지 못한 날이 있으면 후보에 경고를 붙이며 승인은 막지 않는다.
    meals: list[Literal["BREAKFAST", "LUNCH", "DINNER"]] = Field(default_factory=list, max_length=3)

    @field_validator("not_before")
    @classmethod
    def require_offset(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timezone-aware cutoff required")
        return value

    @field_validator("early_end_days")
    @classmethod
    def sort_early_days(cls, days):
        return sorted(set(days))

    @field_validator("required_destination_ids")
    @classmethod
    def remove_duplicates(cls, ids):
        return list(dict.fromkeys(ids))


class ScheduledChange(ProposalSchema):
    day_index: Day
    sort_order: Day
    start: time
    end: time
    start_offset_minutes: Offset | None = None
    end_offset_minutes: Offset | None = None

    @field_validator("start", "end", mode="before")
    @classmethod
    def parse_local_time(cls, raw):
        if not isinstance(raw, str):
            raise ValueError("local time required")
        value = time.fromisoformat(raw)
        if value.tzinfo is not None:
            raise ValueError("local clock time required")
        return value


class Add(ScheduledChange):
    action: Literal["ADD"]
    ref: Annotated[str, Field(pattern=r"^[DM][1-9][0-9]{0,5}$")]


class Move(ScheduledChange):
    action: Literal["MOVE"]
    ref: Annotated[str, Field(pattern=r"^I[1-9][0-9]{0,5}$")]


class Remove(ProposalSchema):
    action: Literal["REMOVE"]
    ref: Annotated[str, Field(pattern=r"^I[1-9][0-9]{0,5}$")]


class ModelCandidate(ProposalSchema):
    changes: list[Annotated[Add | Move | Remove, Field(discriminator="action")]] = Field(min_length=1, max_length=12)


class ModelOutput(ProposalSchema):
    candidates: list[ModelCandidate] = Field(max_length=3)
