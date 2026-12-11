"""Pydantic DTOs exercised by the additional domestic API smoke tests."""

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from api_test_support import KST


Money = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
FuelKind = Literal["B027", "B034", "D047", "K015"]


class ExternalRefDTO(BaseModel):
    provider: str
    external_id: str


class CoordinateDTO(BaseModel):
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]


class LocationDTO(BaseModel):
    name: str
    external_ref: ExternalRefDTO | None = None
    coordinate: CoordinateDTO | None = None


class CostDTO(BaseModel):
    amount: Money | None
    currency_code: str = Field(default="KRW", pattern=r"^[A-Z]{3}$")
    cost_type: Literal["FARE", "TOLL", "FUEL", "PARKING", "TOTAL", "UNKNOWN"]
    cost_basis: Literal["PER_PERSON", "GROUP", "UNKNOWN"]
    amount_status: Literal["PROVIDED", "ESTIMATED", "CALCULATED", "UNKNOWN"]
    party_size: int | None = Field(default=None, gt=0)
    source: str

    @model_validator(mode="after")
    def check_amount_status(self):
        if (self.amount is None) != (self.amount_status == "UNKNOWN"):
            raise ValueError("UNKNOWN must correspond to a missing amount")
        return self


class ScheduleDTO(BaseModel):
    service_ref: ExternalRefDTO | None = None
    service_name: str | None = None
    service_number: str | None = None
    operator: str | None = None
    departure_location: LocationDTO
    arrival_location: LocationDTO
    departure_at: AwareDatetime
    arrival_at: AwareDatetime
    schedule_status: Literal["SCHEDULED"] = "SCHEDULED"

    @model_validator(mode="after")
    def check_time_order(self):
        if self.arrival_at < self.departure_at:
            raise ValueError("arrival_at must be at or after departure_at")
        return self


class TransportLegDTO(BaseModel):
    origin: LocationDTO
    destination: LocationDTO
    distance_m: int | None = Field(default=None, ge=0)
    duration_sec: int | None = Field(default=None, ge=0)
    schedule: ScheduleDTO | None = None


class TransportOptionDTO(BaseModel):
    option_id: str | None = None
    provider: str
    external_ref: ExternalRefDTO | None = None
    mode: Literal["WALK", "CAR", "RAIL", "BUS", "SUBWAY", "TRAM", "TRANSIT", "TAXI", "FLIGHT", "OTHER"]
    requested_mode: str | None = None
    service_type: Literal["EXPRESS_BUS", "INTERCITY_BUS", "CITY_BUS", "UNKNOWN"] | None = None
    origin: LocationDTO
    destination: LocationDTO
    distance_m: int | None = Field(default=None, ge=0)
    duration_sec: int | None = Field(default=None, ge=0)
    includes_waiting: bool | None = None
    time_type: Literal["SCHEDULED", "ESTIMATED"]
    costs: list[CostDTO] = Field(default_factory=list)
    total_cost: CostDTO | None = None
    schedule: ScheduleDTO | None = None
    transfer_count: int | None = Field(default=None, ge=0)
    legs: list[TransportLegDTO] = Field(default_factory=list)
    geometry: list[CoordinateDTO] | None = None
    verification_status: Literal["PROVIDER_RESPONSE", "HISTORICAL_RESPONSE"]
    fetched_at: AwareDatetime | None
    expires_at: AwareDatetime | None = None


class FuelPriceDTO(BaseModel):
    provider: Literal["OPINET"] = "OPINET"
    product_code: FuelKind
    product_name: str
    price_per_liter: Money = Field(gt=0)
    currency_code: Literal["KRW"] = "KRW"
    trade_date: date
    fetched_at: AwareDatetime


def amount(value):
    if value in (None, ""):
        return None
    parsed = Decimal(str(value))
    if not parsed.is_finite() or parsed < 0:
        raise ValueError("invalid amount")
    return parsed


def cost(value, kind, basis, source, *, status="PROVIDED"):
    return CostDTO(amount=value, cost_type=kind, cost_basis=basis, source=source,
                   amount_status="UNKNOWN" if value is None else status)


def tago_time(value):
    digit = str(value)
    formats = {12: "%Y%m%d%H%M", 14: "%Y%m%d%H%M%S"}
    if not digit.isascii() or not digit.isdigit() or len(digit) not in formats:
        raise ValueError("unexpected TAGO timestamp")
    return datetime.strptime(digit, formats[len(digit)]).replace(tzinfo=KST)


def tago_location(name, external_id):
    return LocationDTO(name=name, external_ref=ExternalRefDTO(provider="TAGO", external_id=external_id))


def scheduled_option(origin, destination, row, mode, *, fetched_at, fare, operator=None, number=None, grade=None,
                     service_type=None):
    schedule = ScheduleDTO(service_name=grade, service_number=number, operator=operator,
                           departure_location=origin, arrival_location=destination,
                           departure_at=tago_time(row["depPlandTime"]), arrival_at=tago_time(row["arrPlandTime"]))
    return TransportOptionDTO(provider="TAGO", mode=mode, requested_mode=mode, origin=origin,
                                destination=destination, service_type=service_type,
                                duration_sec=int((schedule.arrival_at - schedule.departure_at).total_seconds()),
                                includes_waiting=False, time_type="SCHEDULED", costs=[fare], schedule=schedule,
                                verification_status="PROVIDER_RESPONSE" if fetched_at else "HISTORICAL_RESPONSE",
                                fetched_at=fetched_at)


def car_costs(distance_m, toll, efficiency_km_per_liter, price: FuelPriceDTO | None):
    toll = amount(toll)
    efficiency = amount(efficiency_km_per_liter)
    if not isinstance(distance_m, int) or isinstance(distance_m, bool) or distance_m < 0:
        raise ValueError("invalid distance")
    if efficiency == 0:
        raise ValueError("efficiency must be positive")
    fuel = None
    if efficiency is not None and price is not None:
        fuel = (Decimal(distance_m) / Decimal(1000) / efficiency * price.price_per_liter)
        fuel = fuel.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    parts = [cost(toll, "TOLL", "GROUP", "KAKAO_MOBILITY"),
             cost(fuel, "FUEL", "GROUP", "OPINET", status="ESTIMATED")]
    total = None if toll is None or fuel is None else toll + fuel
    return parts, cost(total, "TOTAL", "GROUP", "KAKAO_MOBILITY+OPINET", status="ESTIMATED")
