"""P대로 external API DTO v1.2. Python 3.11+, Pydantic 2.
Transport DTOs are not persistence models. Apply provider policy before use.
"""
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Generic, TypeVar, Annotated
from zoneinfo import ZoneInfo
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator, field_validator

class Mode(StrEnum):
    WALK='WALK'; CAR='CAR'; RAIL='RAIL'; BUS='BUS'; SUBWAY='SUBWAY'; TRAM='TRAM'; TRANSIT='TRANSIT'; TAXI='TAXI'; FLIGHT='FLIGHT'; OTHER='OTHER'
class ServiceType(StrEnum):
    EXPRESS_BUS='EXPRESS_BUS'; INTERCITY_BUS='INTERCITY_BUS'; CITY_BUS='CITY_BUS'; DOMESTIC_FLIGHT='DOMESTIC_FLIGHT'; UNKNOWN='UNKNOWN'
class LocationType(StrEnum):
    PLACE='PLACE'; STATION='STATION'; TERMINAL='TERMINAL'; AIRPORT='AIRPORT'; STOP='STOP'; ADDRESS='ADDRESS'; COORDINATE='COORDINATE'
class CostType(StrEnum):
    FARE='FARE'; TOLL='TOLL'; FUEL='FUEL'; PARKING='PARKING'; TOTAL='TOTAL'; UNKNOWN='UNKNOWN'
class CostBasis(StrEnum):
    PER_PERSON='PER_PERSON'; GROUP='GROUP'; UNKNOWN='UNKNOWN'
class AmountStatus(StrEnum):
    PROVIDED='PROVIDED'; ESTIMATED='ESTIMATED'; CALCULATED='CALCULATED'; UNKNOWN='UNKNOWN'
class PriceKind(StrEnum):
    REFERENCE='REFERENCE'; ESTIMATE='ESTIMATE'; FARE='FARE'; UNKNOWN='UNKNOWN'
class TimeType(StrEnum):
    SCHEDULED='SCHEDULED'; ESTIMATED='ESTIMATED'; REALTIME='REALTIME'; UNKNOWN='UNKNOWN'
class VerificationStatus(StrEnum):
    VERIFIED='VERIFIED'; PARTIAL='PARTIAL'; UNVERIFIED='UNVERIFIED'; UNSUPPORTED='UNSUPPORTED'; WALK_ONLY='WALK_ONLY'
class SupportStatus(StrEnum):
    UNVERIFIED='UNVERIFIED'; SUPPORTED='SUPPORTED'; PARTIAL='PARTIAL'; UNSUPPORTED='UNSUPPORTED'
class SegmentStatus(StrEnum):
    VALID='VALID'; UNVERIFIED='UNVERIFIED'; STALE='STALE'; UNSUPPORTED='UNSUPPORTED'
class ErrorCode(StrEnum):
    AUTH_ERROR='AUTH_ERROR'; INVALID_REQUEST='INVALID_REQUEST'; UNSUPPORTED_MODE='UNSUPPORTED_MODE'; RATE_LIMITED='RATE_LIMITED'; UPSTREAM_TIMEOUT='UPSTREAM_TIMEOUT'; UPSTREAM_ERROR='UPSTREAM_ERROR'; INVALID_RESPONSE='INVALID_RESPONSE'; AMBIGUOUS_EMPTY='AMBIGUOUS_EMPTY'
class FuelType(StrEnum):
    GASOLINE='GASOLINE'; PREMIUM_GASOLINE='PREMIUM_GASOLINE'; DIESEL='DIESEL'; LPG='LPG'

NonnegativeInt=Annotated[int, Field(ge=0, strict=True)]
PositiveInt=Annotated[int, Field(gt=0, strict=True)]
Money=Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
PositiveDecimal=Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
CurrencyCode=Annotated[str, Field(pattern=r'^[A-Z]{3}$')]
CountryCode=Annotated[str, Field(pattern=r'^[A-Z]{2}$')]
Nonempty=Annotated[str, Field(min_length=1)]
class DTO(BaseModel):
    model_config=ConfigDict(extra='forbid', validate_assignment=True)
class CoordinateDTO(DTO):
    latitude: float=Field(ge=-90,le=90,allow_inf_nan=False)
    longitude: float=Field(ge=-180,le=180,allow_inf_nan=False)
class LocationDTO(DTO):
    name: Nonempty
    location_type: LocationType
    provider: str|None=None
    external_id: str|None=None
    country_code: CountryCode|None=None
    city_name: str|None=None
    address: str|None=None
    coordinate: CoordinateDTO|None=None
    timezone: str|None=None
    @field_validator('timezone')
    @classmethod
    def valid_tz(cls,v):
        if v is not None:
            try: ZoneInfo(v)
            except Exception as e: raise ValueError('invalid IANA timezone') from e
        return v
    @model_validator(mode='after')
    def validate_source(self):
        if self.external_id is not None and not self.provider: raise ValueError('external ID requires provider')
        if self.location_type==LocationType.COORDINATE and self.coordinate is None: raise ValueError('coordinate required')
        return self
class PlaceAttributionDTO(DTO):
    provider: str = Field(min_length=1, max_length=300)
    provider_uri: str|None = Field(default=None, max_length=2000)

class PlaceDTO(DTO):
    provider: Nonempty
    external_id: Nonempty
    location: LocationDTO
    name_local: str|None=None
    category: str|None=None
    source_categories: list[str]=Field(default_factory=list)
    description: str|None=None
    image_urls: list[str]=Field(default_factory=list)
    opening_hours: list[str]=Field(default_factory=list)
    rating: Money|None=None
    review_count: NonnegativeInt|None=None
    attributions: list[PlaceAttributionDTO]=Field(default_factory=list, max_length=50)
    fetched_at: AwareDatetime
    @model_validator(mode='after')
    def consistent_source(self):
        if self.location.provider not in (None,self.provider) or self.location.external_id not in (None,self.external_id): raise ValueError('inconsistent place reference')
        return self
class CostDTO(DTO):
    amount: Money|None=None
    currency_code: CurrencyCode|None=None
    cost_type: CostType
    cost_basis: CostBasis=CostBasis.UNKNOWN
    amount_status: AmountStatus=AmountStatus.UNKNOWN
    price_kind: PriceKind=PriceKind.UNKNOWN
    party_size: PositiveInt|None=None
    source: str|None=None
    @model_validator(mode='after')
    def consistent_amount(self):
        if self.amount is None:
            if self.amount_status!=AmountStatus.UNKNOWN: raise ValueError('missing amount must be UNKNOWN')
        elif self.currency_code is None or self.amount_status==AmountStatus.UNKNOWN: raise ValueError('known amount requires currency and known status')
        return self
class ScheduleDTO(DTO):
    route_ref: str|None=None
    service_ref: str|None=None
    service_name: str|None=None
    service_number: str|None=None
    service_class: str|None=None
    operator: str|None=None
    departure_location: LocationDTO
    arrival_location: LocationDTO
    departure_at: AwareDatetime
    arrival_at: AwareDatetime
    schedule_status: TimeType=TimeType.UNKNOWN
    @model_validator(mode='after')
    def chronology(self):
        if self.arrival_at.timestamp()<self.departure_at.timestamp(): raise ValueError('arrival before departure')
        return self
class TransportLegDTO(DTO):
    sequence: NonnegativeInt
    mode: Mode
    transport_service_type: ServiceType|None=None
    origin: LocationDTO
    destination: LocationDTO
    distance_m: NonnegativeInt|None=None
    duration_sec: NonnegativeInt|None=None
    line_name: str|None=None
    line_number: str|None=None
    stop_count: NonnegativeInt|None=None
    schedule: ScheduleDTO|None=None
    geometry: list[CoordinateDTO]|None=None
    @model_validator(mode='after')
    def service_mode(self):
        validate_service(self.mode,self.transport_service_type); return self

def validate_service(mode,service):
    if service in (None,ServiceType.UNKNOWN): return
    if service==ServiceType.DOMESTIC_FLIGHT and mode!=Mode.FLIGHT: raise ValueError('flight service requires FLIGHT')
    if service in (ServiceType.EXPRESS_BUS,ServiceType.INTERCITY_BUS,ServiceType.CITY_BUS) and mode!=Mode.BUS: raise ValueError('bus service requires BUS')
class FuelPriceDTO(DTO):
    provider: Nonempty
    fuel_type: FuelType
    unit_price: PositiveDecimal
    currency_code: CurrencyCode
    price_date: date|None=None
    fetched_at: AwareDatetime|None=None
class FuelEstimateDTO(DTO):
    distance_m: NonnegativeInt|None=None
    efficiency_km_per_l: PositiveDecimal=Decimal('12')
    fuel_type: FuelType=FuelType.GASOLINE
    fuel_price: FuelPriceDTO|None=None
    estimated_fuel_cost: CostDTO|None=None
    @model_validator(mode='after')
    def consistent_fuel(self):
        if self.fuel_price and self.fuel_price.fuel_type!=self.fuel_type: raise ValueError('fuel mismatch')
        if self.estimated_fuel_cost and self.estimated_fuel_cost.amount is not None:
            if self.distance_m is None or self.fuel_price is None: raise ValueError('missing fuel inputs')
            if self.estimated_fuel_cost.currency_code!=self.fuel_price.currency_code or self.estimated_fuel_cost.cost_type!=CostType.FUEL: raise ValueError('fuel cost mismatch')
        return self
class TransportOptionDTO(DTO):
    option_id: Nonempty
    provider: Nonempty
    external_ref: str|None=None
    mode: Mode
    requested_mode: Mode
    transport_service_type: ServiceType|None=None
    origin: LocationDTO
    destination: LocationDTO
    distance_m: NonnegativeInt|None=None
    duration_sec: NonnegativeInt|None=None
    includes_waiting: bool|None=None
    time_type: TimeType=TimeType.UNKNOWN
    costs: list[CostDTO]=Field(default_factory=list)
    schedule: ScheduleDTO|None=None
    transfer_count: NonnegativeInt|None=None
    legs: list[TransportLegDTO]|None=None
    geometry: list[CoordinateDTO]|None=None
    verification_status: VerificationStatus=VerificationStatus.UNVERIFIED
    fetched_at: AwareDatetime
    expires_at: AwareDatetime|None=None
    total_cost: CostDTO|None=None
    fuel_estimate: FuelEstimateDTO|None=None
    @model_validator(mode='after')
    def consistency(self):
        validate_service(self.mode,self.transport_service_type)
        if self.legs is not None and [l.sequence for l in self.legs]!=list(range(len(self.legs))): raise ValueError('legs must be consecutive from zero')
        if self.expires_at and self.expires_at.timestamp()<self.fetched_at.timestamp(): raise ValueError('expiry before fetch')
        if self.total_cost and self.total_cost.cost_type!=CostType.TOTAL: raise ValueError('total_cost must be TOTAL')
        if self.requested_mode==Mode.TRANSIT and self.mode==Mode.WALK and self.verification_status!=VerificationStatus.WALK_ONLY: raise ValueError('transit walk fallback requires WALK_ONLY')
        return self
class RouteQueryDTO(DTO):
    origin: LocationDTO
    destination: LocationDTO
    departure_at: AwareDatetime|None=None
    arrival_deadline: AwareDatetime|None=None
    party_size: PositiveInt=1
    base_currency_code: CurrencyCode='KRW'
    allowed_modes: list[Mode]=Field(default_factory=list)
    budget: Money|None=None
    budget_is_hard_limit: bool=False
    efficiency_km_per_l: PositiveDecimal=Decimal('12')
    fuel_type: FuelType=FuelType.GASOLINE
    manual_fuel_price: FuelPriceDTO|None=None
    @model_validator(mode='after')
    def constraints(self):
        if self.departure_at and self.arrival_deadline and self.arrival_deadline.timestamp()<self.departure_at.timestamp(): raise ValueError('invalid time window')
        if self.budget_is_hard_limit and self.budget is None: raise ValueError('hard limit requires budget')
        if len(set(self.allowed_modes))!=len(self.allowed_modes): raise ValueError('duplicate modes')
        if self.manual_fuel_price and (self.manual_fuel_price.provider!='MANUAL' or self.manual_fuel_price.fuel_type!=self.fuel_type): raise ValueError('invalid manual fuel price')
        return self
class ExchangeRateDTO(DTO):
    provider: Nonempty
    from_currency: CurrencyCode
    to_currency: CurrencyCode
    rate: PositiveDecimal
    requested_date: date|None=None
    rate_date: date|None=None
    rate_source: str|None=None
    fetched_at: AwareDatetime
    @model_validator(mode='after')
    def same_currency(self):
        if self.from_currency==self.to_currency and self.rate!=1: raise ValueError('same currency rate must be 1')
        return self
class ErrorDTO(DTO):
    code: ErrorCode
    message: Nonempty
    upstream_code: str|None=None
    http_status: int|None=Field(default=None,ge=100,le=599)
    retryable: bool=False
T=TypeVar('T')
class ApiResultDTO(DTO,Generic[T]):
    schema_version: str='1.2'
    ok: bool
    provider: Nonempty
    data: T|None=None
    error: ErrorDTO|None=None
    warnings: list[str]=Field(default_factory=list)
    fetched_at: AwareDatetime
    @model_validator(mode='after')
    def result(self):
        if self.ok and (self.error is not None or self.data is None): raise ValueError('success requires data and no error')
        if not self.ok and (self.error is None or self.data is not None): raise ValueError('failure requires error and null data')
        return self
