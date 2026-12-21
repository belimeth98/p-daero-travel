import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import unquote
from zoneinfo import ZoneInfo

from common.dto import LocationDTO, ScheduleDTO, TransportOptionDTO
from common.enums import (
    AmountStatus, CostBasis, CostType, ErrorCode, LocationType, Mode, PriceKind, ServiceType, TimeType,
    VerificationStatus,
)
from integrations.policies import ProviderPolicy

from .common import AdapterFailure, DomesticAdapter, krw_cost, nonnegative, option_id, tago_error, whole_number


KST = ZoneInfo("Asia/Seoul")
BASE_URL = "https://apis.data.go.kr/1613000"
PAGE_SIZE = 100
LOOKUP_PAGE_SIZE = 1000
MAX_PAGES = 5
TAGO_POLICY = ProviderPolicy(
    persist_fields=frozenset({
        "fetched_at", "duration_sec", "time_type", "transfer_count", "includes_waiting",
        "schedule.route_ref", "schedule.service_number", "schedule.service_class",
        "schedule.operator", "schedule.departure_at", "schedule.arrival_at",
        "schedule.departure_location.external_id", "schedule.arrival_location.external_id",
        "costs.amount", "costs.currency_code", "costs.cost_type", "costs.cost_basis", "costs.price_kind",
        "costs.amount_status",
    }),
    display_fields=frozenset({
        "schedule", "costs", "duration_sec", "transfer_count", "includes_waiting",
        "time_type", "verification_status", "fetched_at",
    }),
    calculation_fields=frozenset({"costs", "duration_sec", "transfer_count", "schedule.arrival_at"}),
)


@dataclass(frozen=True)
class TagoService:
    resource: str
    mode: Mode
    location_type: LocationType
    lookup_operation: str
    timetable_operation: str
    lookup_id: str
    lookup_name: str
    origin_parameter: str
    destination_parameter: str
    fare_field: str
    service_type: ServiceType | None = None
    class_field: str | None = None


TRAIN = TagoService("TrainInfo", Mode.RAIL, LocationType.STATION, "GetCtyAcctoTrainSttnList",
                    "GetStrtpntAlocFndTrainInfo", "nodeid", "nodename", "depPlaceId", "arrPlaceId",
                    "adultcharge", class_field="traingradename")
EXPRESS_BUS = TagoService("ExpBusInfo", Mode.BUS, LocationType.TERMINAL, "GetExpBusTrminlList",
                          "GetStrtpntAlocFndExpbusInfo", "terminalid", "terminalnm", "depTerminalId",
                          "arrTerminalId", "charge", ServiceType.EXPRESS_BUS, "gradenm")
INTERCITY_BUS = TagoService("SuburbsBusInfo", Mode.BUS, LocationType.TERMINAL, "GetSuberbsBusTrminlList",
                            "GetStrtpntAlocFndSuberbsBusInfo", "terminalid", "terminalnm", "depTerminalId",
                            "arrTerminalId", "charge", ServiceType.INTERCITY_BUS, "gradenm")
DOMESTIC_FLIGHT = TagoService("DmstcFlightNvgInfo", Mode.FLIGHT, LocationType.AIRPORT, "GetArprtList",
                              "GetFlightOpratInfoList", "airportid", "airportnm", "depAirportId",
                              "arrAirportId", "economycharge", ServiceType.DOMESTIC_FLIGHT)

SERVICE_KEYS = {TRAIN: "TAGO_TRAIN", EXPRESS_BUS: "TAGO_EXPRESS_BUS", INTERCITY_BUS: "TAGO_INTERCITY_BUS",
                DOMESTIC_FLIGHT: "TAGO_DOMESTIC_FLIGHT"}


@dataclass(frozen=True)
class StopQuery:
    name: str = ""
    city_code: str = ""


class TagoAdapter(DomesticAdapter):
    provider = "TAGO"

    def __init__(self, key, service, *, client=None):
        super().__init__(unquote(key or ""), client=client)
        self.service = service

    def lookup(self, query):
        return self.result(self.find_locations, query)

    def find_locations(self, query, now):
        name = query.name.strip()
        if len(name) > 100:
            raise AdapterFailure(ErrorCode.INVALID_REQUEST)
        if self.service == TRAIN:
            if re.fullmatch(r"[0-9]{1,4}", query.city_code) is None:
                raise AdapterFailure(ErrorCode.INVALID_REQUEST, message="열차역을 조회할 TAGO 도시 코드를 보내 주세요.")
            params = {"cityCode": query.city_code}
        elif self.service.location_type == LocationType.TERMINAL:
            params = {"terminalNm": name} if name else {}
        else:
            params = {}
        rows, warnings = self.rows(self.service.lookup_operation, params, page_size=LOOKUP_PAGE_SIZE)
        locations = []
        for row in rows:
            external_id = text_field(row[self.service.lookup_id])
            label = text_field(row[self.service.lookup_name])
            if not external_id or not label:
                raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
            if name.casefold() in label.casefold():
                locations.append(LocationDTO(
                    name=label, location_type=self.service.location_type, provider=self.provider,
                    external_id=external_id, country_code="KR", city_name=text_field(row.get("cityname")),
                    timezone=KST.key,
                ))
        return locations, warnings

    def fetch_data(self, query, now):
        if query.allowed_modes and self.service.mode not in query.allowed_modes:
            raise AdapterFailure(ErrorCode.UNSUPPORTED_MODE)
        origin_id = self.reference(query.origin)
        destination_id = self.reference(query.destination)
        if origin_id == destination_id or query.departure_at is None:
            raise AdapterFailure(ErrorCode.INVALID_REQUEST)
        departure = query.departure_at.astimezone(KST)
        if self.service == INTERCITY_BUS and departure.date() != now.astimezone(KST).date():
            raise AdapterFailure(ErrorCode.UNSUPPORTED_MODE, message="TAGO 시외버스 시간표는 한국 시간 기준 당일만 조회할 수 있어요.")
        rows, warnings = self.rows(self.service.timetable_operation, {
            self.service.origin_parameter: origin_id, self.service.destination_parameter: destination_id,
            "depPlandTime": departure.strftime("%Y%m%d"),
        })
        options = []
        invalid_rows = 0
        for row in rows:
            try:
                option = self.normalize(row, query, now)
                if option.schedule.departure_at.date() != departure.date():
                    raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
            except (AdapterFailure, ValueError, TypeError, KeyError, AttributeError, OverflowError):
                invalid_rows += 1
                continue
            if option.schedule.departure_at >= departure:
                options.append(option)
        if rows and invalid_rows == len(rows):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        if invalid_rows:
            warnings = [*warnings, "TAGO_INVALID_ROWS_SKIPPED"]
        return list({option.option_id: option for option in options}.values()), warnings

    def reference(self, location):
        if (location.provider not in {self.provider, SERVICE_KEYS[self.service]} or location.location_type != self.service.location_type
                or location.country_code not in {None, "KR"}
                or re.fullmatch(r"[A-Za-z0-9_-]{1,50}", location.external_id or "") is None):
            raise AdapterFailure(ErrorCode.INVALID_REQUEST, message="해당 TAGO 역·터미널·공항 ID를 보내 주세요.")
        return location.external_id

    def rows(self, operation, params, *, page_size=PAGE_SIZE):
        rows = []
        for page in range(1, MAX_PAGES + 1):
            payload = self.client.request(f"{BASE_URL}/{self.service.resource}/{operation}", params={
                "serviceKey": self.key, "_type": "json", "pageNo": page, "numOfRows": page_size, **params,
            })
            if "OpenAPI_ServiceResponse" in payload:
                tago_error(payload["OpenAPI_ServiceResponse"]["cmmMsgHeader"]["returnReasonCode"])
            response = payload["response"]
            code = str(response["header"]["resultCode"]).strip()
            if code in {"3", "03"} and page == 1:
                return [], []
            if code not in {"0", "00"}:
                tago_error(code)
            body = response["body"]
            total = whole_number(body["totalCount"]) if body.get("totalCount") is not None else None
            if total is None and "items" not in body:
                raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
            items = body.get("items")
            if items is None or items == "" or items == []:
                items = {}
            batch = items.get("item", [])
            if isinstance(batch, dict):
                batch = [batch]
            if not isinstance(batch, list) or (not batch and total is not None and total > len(rows)):
                raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
            rows.extend({key.lower(): value for key, value in row.items()} for row in batch)
            if (total is not None and len(rows) >= total) or (total is None and len(batch) < page_size):
                return rows, []
        return rows, ["TAGO_RESULTS_TRUNCATED"]

    def normalize(self, row, query, now):
        depart, arrive = timetable_datetime(row["depplandtime"]), timetable_datetime(row["arrplandtime"])
        if arrive <= depart:
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        number = text_field(row.get("vihicleid") if self.service == DOMESTIC_FLIGHT else row.get("trainno"))
        amount = nonnegative(row.get(self.service.fare_field))
        if self.service == DOMESTIC_FLIGHT and amount == 0:
            amount = None
        schedule = ScheduleDTO(
            route_ref=text_field(row.get("routeid")), service_number=number,
            service_class=text_field(row.get(self.service.class_field)) if self.service.class_field else None,
            operator=text_field(row.get("airlinenm")), departure_location=query.origin, arrival_location=query.destination,
            departure_at=depart, arrival_at=arrive, schedule_status=TimeType.SCHEDULED,
        )
        fare = krw_cost(amount, CostType.FARE, CostBasis.PER_PERSON, self.provider,
                        amount_status=AmountStatus.PROVIDED, price_kind=PriceKind.REFERENCE)
        return TransportOptionDTO(
            option_id=option_id(self.provider, self.service.resource, query.origin.external_id,
                                query.destination.external_id, depart.isoformat(), arrive.isoformat(),
                                number, schedule.route_ref, schedule.service_class, schedule.operator, amount),
            provider=self.provider, mode=self.service.mode, requested_mode=self.service.mode,
            transport_service_type=self.service.service_type, origin=query.origin, destination=query.destination,
            duration_sec=int((arrive - depart).total_seconds()), time_type=TimeType.SCHEDULED, schedule=schedule,
            includes_waiting=False, transfer_count=0,
            costs=[fare], verification_status=(VerificationStatus.VERIFIED if amount is not None
                                              else VerificationStatus.PARTIAL), fetched_at=now,
        )


def text_field(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    return str(value).strip() or None


def timetable_datetime(value):
    digits = str(value)
    if re.fullmatch(r"[0-9]{12}([0-9]{2})?", digits) is None:
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    template = "%Y%m%d%H%M" if len(digits) == 12 else "%Y%m%d%H%M%S"
    return datetime.strptime(digits, template).replace(tzinfo=KST)
