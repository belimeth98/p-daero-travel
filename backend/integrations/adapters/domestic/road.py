from urllib.parse import quote, unquote

from common.dto import TransportOptionDTO
from common.enums import AmountStatus, CostBasis, CostType, ErrorCode, Mode, PriceKind, TimeType, VerificationStatus
from integrations.policies import ProviderPolicy

from .common import AdapterFailure, DomesticAdapter, krw_cost, nonnegative, option_id, whole_number


ROUTE_FIELDS = frozenset({"distance_m", "duration_sec", "mode", "verification_status", "fetched_at", "time_type"})
ROAD_POLICIES = {
    "KAKAO_TRANSIT": ProviderPolicy(display_fields=ROUTE_FIELDS | {"costs", "transfer_count"}),
    "KAKAO_MOBILITY": ProviderPolicy(display_fields=ROUTE_FIELDS | {"costs", "fuel_estimate", "total_cost"},
                                     calculation_fields=frozenset({"distance_m", "costs"})),
    "KAKAO_TAXI": ProviderPolicy(display_fields=ROUTE_FIELDS | {"costs"},
                                 calculation_fields=frozenset({"distance_m", "costs"})),
    "TMAP": ProviderPolicy(display_fields=ROUTE_FIELDS),
    "ODSAY": ProviderPolicy(display_fields=ROUTE_FIELDS | {"costs", "transfer_count"}),
}


class RoadAdapter(DomesticAdapter):
    mode: Mode

    def fetch_data(self, query, now):
        if query.allowed_modes and self.mode not in query.allowed_modes:
            raise AdapterFailure(ErrorCode.UNSUPPORTED_MODE)
        if any(place.country_code not in {None, "KR"} for place in (query.origin, query.destination)):
            raise AdapterFailure(ErrorCode.UNSUPPORTED_MODE)
        start, end = query.origin.coordinate, query.destination.coordinate
        if start is None or end is None:
            raise AdapterFailure(ErrorCode.INVALID_REQUEST)
        return self.directions(query, start, end, now)

    def option(self, query, now, index, *, distance, duration, mode=None, **fields):
        return TransportOptionDTO(
            option_id=option_id(self.provider, query.origin.coordinate, query.destination.coordinate,
                                index, distance, duration, mode or self.mode),
            provider=self.provider, mode=mode or self.mode, requested_mode=self.mode,
            origin=query.origin, destination=query.destination, distance_m=distance,
            duration_sec=duration, time_type=TimeType.ESTIMATED, fetched_at=now, **fields,
        )


class KakaoMobilityAdapter(RoadAdapter):
    provider = "KAKAO_MOBILITY"
    mode = Mode.CAR
    url = "https://apis-navi.kakaomobility.com/v1/directions"

    def route_cost(self, summary):
        return krw_cost(nonnegative((summary.get("fare") or {}).get("toll")), CostType.TOLL, CostBasis.GROUP,
                        self.provider, amount_status=AmountStatus.PROVIDED, price_kind=PriceKind.ESTIMATE)

    def directions(self, query, start, end, now):
        payload = self.client.request(self.url, params={
            "origin": f"{start.longitude},{start.latitude}",
            "destination": f"{end.longitude},{end.latitude}", "summary": "true",
        }, headers={"Authorization": f"KakaoAK {self.key}"})
        if str(payload.get("code")) in {"-10", "-429"}:
            raise AdapterFailure(ErrorCode.RATE_LIMITED, retryable=True)
        routes = payload["routes"]
        if not isinstance(routes, list):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        options = []
        for index, route in enumerate(routes):
            code = whole_number(route["result_code"])
            if code in {1, 101, 102, 103, 104, 105, 106, 107}:
                continue
            if code != 0:
                raise AdapterFailure(ErrorCode.UPSTREAM_ERROR)
            summary = route["summary"]
            cost = self.route_cost(summary)
            options.append(self.option(query, now, index, distance=whole_number(summary["distance"]),
                                       duration=whole_number(summary["duration"]), costs=[cost],
                                       verification_status=VerificationStatus.VERIFIED if cost.amount is not None
                                       else VerificationStatus.PARTIAL))
        warnings = ["CURRENT_ROAD_ESTIMATE"] if query.departure_at is not None else []
        return options, warnings


class KakaoTaxiAdapter(KakaoMobilityAdapter):
    """Use the provider's taxi estimate, independently of the legacy driving/fuel flow."""
    mode = Mode.TAXI

    def route_cost(self, summary):
        return krw_cost(nonnegative((summary.get("fare") or {}).get("taxi")), CostType.FARE, CostBasis.GROUP,
                        self.provider, amount_status=AmountStatus.PROVIDED, price_kind=PriceKind.ESTIMATE)


class TmapWalkingAdapter(RoadAdapter):
    provider = "TMAP"
    mode = Mode.WALK
    url = "https://apis.openapi.sk.com/tmap/routes/pedestrian"

    def directions(self, query, start, end, now):
        payload = self.client.request(self.url, params={"version": 1}, headers={"appKey": self.key}, body={
            "startX": start.longitude, "startY": start.latitude, "endX": end.longitude, "endY": end.latitude,
            "startName": quote(query.origin.name), "endName": quote(query.destination.name),
            "reqCoordType": "WGS84GEO", "resCoordType": "WGS84GEO",
        })
        if "error" in payload or "tmapError" in payload:
            raise AdapterFailure(ErrorCode.UPSTREAM_ERROR)
        features = payload["features"]
        if not isinstance(features, list):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        if not features:
            return [], []
        summary = features[0]["properties"]
        return [self.option(query, now, 0, distance=whole_number(summary["totalDistance"]),
                            duration=whole_number(summary["totalTime"]),
                            verification_status=VerificationStatus.VERIFIED)], []


class OdsayTransitAdapter(RoadAdapter):
    provider = "ODSAY"
    mode = Mode.TRANSIT
    url = "https://api.odsay.com/v1/api/searchPubTransPathT"

    def directions(self, query, start, end, now):
        payload = self.client.request(self.url, params={
            "SX": start.longitude, "SY": start.latitude, "EX": end.longitude, "EY": end.latitude,
            "apiKey": unquote(self.key), "output": "json",
        })
        if "error" in payload:
            error = payload["error"]
            if isinstance(error, list) and error:
                error = error[0]
            code = str(error["code"])
            message = str(error.get("message") or error.get("msg") or "")
            if "apikeyauthfailed" in message.casefold():
                raise AdapterFailure(ErrorCode.AUTH_ERROR, upstream_code=code)
            if code == "-98":
                return [], ["WALK_SEARCH_SUGGESTED"]
            if code == "-99":
                return [], []
            if code in {"-8", "-9"}:
                raise AdapterFailure(ErrorCode.INVALID_REQUEST)
            raise AdapterFailure(ErrorCode.UPSTREAM_ERROR, retryable=code == "500")
        paths = payload["result"]["path"]
        if not isinstance(paths, list):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        options = [self.normalize(query, path, index, now) for index, path in enumerate(paths)]
        warnings = ["TRANSIT_TIME_NOT_DATE_SPECIFIC"] if query.departure_at is not None else []
        return options, warnings

    def normalize(self, query, path, index, now):
        info = path["info"]
        segments = path["subPath"]
        if not isinstance(segments, list) or not segments:
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        types = [whole_number(segment["trafficType"]) for segment in segments]
        if any(kind not in {1, 2, 3} for kind in types):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        boardings = sum(kind in {1, 2} for kind in types)
        amount = nonnegative(info.get("payment"))
        costs = [krw_cost(amount, CostType.FARE, CostBasis.PER_PERSON, self.provider,
                          amount_status=AmountStatus.PROVIDED, price_kind=PriceKind.REFERENCE)] if boardings else []
        status = VerificationStatus.WALK_ONLY if not boardings else (
            VerificationStatus.VERIFIED if amount is not None else VerificationStatus.PARTIAL
        )
        return self.option(query, now, index, mode=Mode.TRANSIT if boardings else Mode.WALK,
                           distance=whole_number(info["totalDistance"]), duration=whole_number(info["totalTime"]) * 60,
                           costs=costs, transfer_count=max(0, boardings - 1), verification_status=status)
