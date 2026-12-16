"""Google route options for the overseas leg of a trip, without persistence."""
import re
from datetime import UTC
from decimal import Decimal, ROUND_CEILING

from common.dto import CoordinateDTO, CostDTO, LocationDTO, TransportLegDTO, TransportOptionDTO
from common.enums import (
    AmountStatus, CostBasis, CostType, ErrorCode, LocationType, Mode, PriceKind, TimeType, VerificationStatus,
)
from integrations.adapters.domestic.common import AdapterFailure, DomesticAdapter, option_id, whole_number
from integrations.policies import ProviderPolicy
from .places import COUNTRIES, valid_place_id

# Only for transient display on Google Maps. No cache, storage or AI export.
ROUTES_POLICY = ProviderPolicy(display_fields=frozenset({"geometry", "warnings"}))
MODES = {Mode.WALK: "WALK", Mode.CAR: "DRIVE", Mode.TRANSIT: "TRANSIT"}
VEHICLES = {"BUS": Mode.BUS, "SUBWAY": Mode.SUBWAY, "TRAM": Mode.TRAM, "RAIL": Mode.RAIL,
            "HEAVY_RAIL": Mode.RAIL, "HIGH_SPEED_TRAIN": Mode.RAIL, "COMMUTER_TRAIN": Mode.RAIL}


def waypoint(location):
    if location.provider == "GOOGLE_PLACES" and valid_place_id(location.external_id):
        return {"placeId": location.external_id}
    if location.coordinate is None:
        raise AdapterFailure(ErrorCode.INVALID_REQUEST)
    return {"location": {"latLng": location.coordinate.model_dump()}}


def seconds(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,9})?s", value):
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    return int(Decimal(value[:-1]).to_integral_value(rounding=ROUND_CEILING))


def transit_cost(fare):
    if fare is None:
        return CostDTO(cost_type=CostType.FARE, cost_basis=CostBasis.PER_PERSON, source="GOOGLE_ROUTES")
    units = whole_number(fare.get("units", "0"))
    nanos = whole_number(fare.get("nanos", 0))
    if nanos >= 10**9 or isinstance(fare.get("units"), float) or isinstance(fare.get("nanos"), float):
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    return CostDTO(amount=Decimal(units) + Decimal(nanos).scaleb(-9), currency_code=fare["currencyCode"],
                   amount_status=AmountStatus.PROVIDED, price_kind=PriceKind.ESTIMATE,
                   cost_type=CostType.FARE, cost_basis=CostBasis.PER_PERSON, source="GOOGLE_ROUTES")


def stop(data):
    point = data["location"]["latLng"]
    return LocationDTO(name=data["name"], location_type=LocationType.STOP, provider="GOOGLE_ROUTES",
                       coordinate=CoordinateDTO.model_validate(point))


def transit_details(route):
    steps = [step for leg in route.get("legs", []) for step in leg["steps"]]
    if not steps:
        return Mode.TRANSIT, None, None
    if all(step["travelMode"] == "WALK" for step in steps):
        return Mode.WALK, [], 0
    legs = []
    rides = 0
    for step in steps:
        if step["travelMode"] != "TRANSIT":
            if step["travelMode"] != "WALK":
                raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
            continue
        rides += 1
        details = step.get("transitDetails", {})
        stops = details.get("stopDetails", {})
        if not stops.get("departureStop") or not stops.get("arrivalStop"):
            continue
        line = details.get("transitLine", {})
        mode = VEHICLES.get(line.get("vehicle", {}).get("type"), Mode.TRANSIT)
        legs.append(TransportLegDTO(
            sequence=len(legs), mode=mode, origin=stop(stops["departureStop"]),
            destination=stop(stops["arrivalStop"]), line_name=line.get("name"), line_number=line.get("nameShort"),
            stop_count=details.get("stopCount"), distance_m=step.get("distanceMeters"),
            duration_sec=seconds(step["staticDuration"]) if "staticDuration" in step else None,
        ))
    return Mode.TRANSIT, legs if len(legs) == rides else None, max(0, rides-1)


def geometry(route):
    if "polyline" not in route:
        return None
    shape = route["polyline"]["geoJsonLinestring"]
    if shape["type"] != "LineString" or len(shape["coordinates"]) < 2:
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    return [CoordinateDTO(longitude=x, latitude=y) for x, y in shape["coordinates"]]


class GoogleRoutesAdapter(DomesticAdapter):
    provider = "GOOGLE_ROUTES"
    url = "https://routes.googleapis.com/directions/v2:computeRoutes"

    def __init__(self, key, mode, *, client=None, include_geometry=False):
        super().__init__(key, client=client)
        self.mode = mode
        self.include_geometry = include_geometry

    def fetch_data(self, query, now):
        country = query.origin.country_code
        if (country not in COUNTRIES or query.destination.country_code != country or self.mode not in MODES
                or (query.allowed_modes and self.mode not in query.allowed_modes)):
            raise AdapterFailure(ErrorCode.UNSUPPORTED_MODE)
        if country == "JP" and self.mode == Mode.TRANSIT:
            raise AdapterFailure(ErrorCode.UNSUPPORTED_MODE, message="일본 대중교통은 수동으로 입력해 주세요.")
        body = {"origin": waypoint(query.origin), "destination": waypoint(query.destination),
                "travelMode": MODES[self.mode], "languageCode": "ko"}
        mask = ["routes.distanceMeters", "routes.duration"]
        warnings = []
        if self.mode == Mode.TRANSIT:
            mask.extend(["routes.travelAdvisory.transitFare", "routes.legs.steps.travelMode",
                         "routes.legs.steps.transitDetails", "routes.legs.steps.staticDuration",
                         "routes.legs.steps.distanceMeters"])
        if query.departure_at and self.mode != Mode.WALK:
            body["departureTime"] = query.departure_at.astimezone(UTC).isoformat()
        if query.arrival_deadline:
            if self.mode == Mode.TRANSIT and not query.departure_at:
                body["arrivalTime"] = query.arrival_deadline.astimezone(UTC).isoformat()
            else:
                warnings.append("ARRIVAL_DEADLINE_NOT_APPLIED")
        if self.include_geometry:
            mask.extend(["routes.polyline.geoJsonLinestring", "routes.warnings"])
            body["polylineEncoding"] = "GEO_JSON_LINESTRING"
        payload = self.client.request(self.url, params={}, body=body, headers={
            "X-Goog-Api-Key": self.key, "X-Goog-FieldMask": ",".join(mask),
        })
        if "error" in payload:
            raise AdapterFailure(ErrorCode.UPSTREAM_ERROR)
        rows = payload.get("routes", [] if not payload else None)
        if not isinstance(rows, list):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        if self.include_geometry:
            for row in rows:
                notices = row.get("warnings", [])
                if not isinstance(notices, list) or not all(isinstance(n, str) for n in notices):
                    raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
                warnings.extend(notices)
        return [self.normalize(row, query, now, index) for index, row in enumerate(rows)], warnings

    def normalize(self, row, query, now, index):
        duration = seconds(row["duration"])
        distance = whole_number(row["distanceMeters"]) if "distanceMeters" in row else None
        status = VerificationStatus.VERIFIED if distance is not None else VerificationStatus.PARTIAL
        mode, legs, transfers, costs = self.mode, None, None, []
        if mode == Mode.TRANSIT:
            mode, legs, transfers = transit_details(row)
            if mode == Mode.WALK:
                status = VerificationStatus.WALK_ONLY
            else:
                fare = transit_cost(row.get("travelAdvisory", {}).get("transitFare"))
                costs.append(fare)
                if fare.amount is None or legs is None:
                    status = VerificationStatus.PARTIAL
        return TransportOptionDTO(
            option_id=option_id(self.provider, query.origin, query.destination, self.mode, index, distance, duration),
            provider=self.provider, origin=query.origin, destination=query.destination,
            requested_mode=self.mode, mode=mode, duration_sec=duration, distance_m=distance,
            time_type=TimeType.ESTIMATED, verification_status=status, fetched_at=now, costs=costs,
            legs=legs, transfer_count=transfers, geometry=geometry(row) if self.include_geometry else None,
        )
