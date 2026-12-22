"""Kakao public transit summaries for request-only display."""
from common.enums import AmountStatus, CostBasis, CostType, ErrorCode, Mode, PriceKind, VerificationStatus

from .common import AdapterFailure, krw_cost, nonnegative, whole_number
from .road import RoadAdapter


class KakaoTransitAdapter(RoadAdapter):
    provider = "KAKAO_TRANSIT"
    mode = Mode.TRANSIT
    url = "https://dapi.kakao.com/v2/routing/publictraffic"

    def directions(self, query, start, end, now):
        payload = self.client.request(self.url, params={
            "start_x": start.longitude, "start_y": start.latitude,
            "end_x": end.longitude, "end_y": end.latitude,
            "s_name": query.origin.name, "e_name": query.destination.name,
            "input_coord": "WGS84", "output_coord": "WGS84",
        }, headers={"Authorization": f"KakaoAK {self.key}"})
        code = str(payload.get("code", ""))
        if code in {"-10", "-429"}:
            raise AdapterFailure(ErrorCode.RATE_LIMITED, retryable=True)
        if code in {"-401", "-402", "-403"}:
            raise AdapterFailure(ErrorCode.AUTH_ERROR)
        status = payload.get("status")
        if status in {"NO_RESULTS", "STARTNODES_NULL", "ENDNODES_NULL"}:
            return [], []
        if status in {"INVALID_REQUEST", "EQUAL_POINTS"}:
            raise AdapterFailure(ErrorCode.INVALID_REQUEST)
        if status != "OK" or not isinstance(payload.get("routes"), list):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        options = [self.normalize(query, route, index, now) for index, route in enumerate(payload["routes"])]
        warnings = ["TRANSIT_TIME_NOT_DATE_SPECIFIC"] if query.departure_at else []
        return options, warnings

    def normalize(self, query, route, index, now):
        info = route["properties"]
        steps = route["steps"]
        if not isinstance(steps, list) or not steps or info["type"] not in {"BUS", "SUBWAY", "BUS_AND_SUBWAY"}:
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        types = [step["properties"]["type"] for step in steps]
        if any(kind not in {"BUS", "SUBWAY", "WALKING"} for kind in types):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        transit = any(kind != "WALKING" for kind in types)
        fare = nonnegative((info.get("fare") or {}).get("value"))
        costs = [krw_cost(fare, CostType.FARE, CostBasis.PER_PERSON, self.provider,
                         amount_status=AmountStatus.PROVIDED, price_kind=PriceKind.REFERENCE)] if transit else []
        verification = (VerificationStatus.VERIFIED if fare is not None else VerificationStatus.PARTIAL
                        ) if transit else VerificationStatus.WALK_ONLY
        return self.option(query, now, index,
                           distance=whole_number(info["totalDistance"]),
                           duration=whole_number(info["totalTime"]),
                           mode=Mode.TRANSIT if transit else Mode.WALK,
                           transfer_count=whole_number(info["transfers"]),
                           costs=costs, verification_status=verification)
