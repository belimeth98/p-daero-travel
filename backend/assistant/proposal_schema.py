from datetime import time
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProposalSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


Day = Annotated[int, Field(strict=True, ge=1, le=2147483647)]
RecordID = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
Budget = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=4)]
Offset = Annotated[int, Field(strict=True, ge=-840, le=840)]


class Constraints(ProposalSchema):
    from_day_index: Day = 1
    budget: Budget | None = None
    required_destination_ids: list[RecordID] = Field(default_factory=list, max_length=12)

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
    ref: Annotated[str, Field(pattern=r"^D[1-9][0-9]{0,5}$")]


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
