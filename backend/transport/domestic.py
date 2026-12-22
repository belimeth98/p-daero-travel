import os
from datetime import UTC, datetime

from common.dto import ApiResultDTO, ErrorDTO
from common.enums import ErrorCode, Mode
from integrations.adapters.domestic.common import ERROR_MESSAGES
from integrations.adapters.domestic.kakao_transit import KakaoTransitAdapter
from integrations.adapters.domestic.road import ROAD_POLICIES, KakaoMobilityAdapter, KakaoTaxiAdapter, OdsayTransitAdapter, TmapWalkingAdapter
from integrations.registry import AdapterRegistry



ROAD_PROVIDERS = {Mode.CAR: "KAKAO_MOBILITY", Mode.WALK: "TMAP", Mode.TRANSIT: "KAKAO_TRANSIT", Mode.TAXI: "KAKAO_TAXI"}


def eligible_providers(query, *, transit_provider="KAKAO_TRANSIT"):
    origin, destination = query.origin, query.destination
    if any(place.country_code not in {None, "KR"} for place in (origin, destination)):
        return []
    if origin.coordinate is None or destination.coordinate is None:
        return []
    allowed = set(query.allowed_modes) or set(Mode)
    return [transit_provider if mode == Mode.TRANSIT else provider
            for mode, provider in ROAD_PROVIDERS.items() if mode in allowed]


class DomesticTransport:
    """Live road and transit lookups used to check travel time between itineraries."""

    def __init__(self, *, env=None, client=None):
        env = os.environ if env is None else env
        default_transit = "KAKAO_TRANSIT" if env.get("KAKAO_REST_API_KEY") or not env.get("ODSAY_API_KEY") else "ODSAY"
        self.transit_provider = env.get("DOMESTIC_TRANSIT_PROVIDER", default_transit).strip().upper()
        if self.transit_provider not in {"KAKAO_TRANSIT", "ODSAY"}:
            raise ValueError("DOMESTIC_TRANSIT_PROVIDER must be KAKAO_TRANSIT or ODSAY")
        self.routes = AdapterRegistry()
        for adapter_class, key_name in (
            (KakaoMobilityAdapter, "KAKAO_REST_API_KEY"),
            (TmapWalkingAdapter, "TMAP_APP_KEY"),
            (OdsayTransitAdapter, "ODSAY_API_KEY"),
            (KakaoTransitAdapter, "KAKAO_REST_API_KEY"),
        ):
            provider = adapter_class.provider
            self.routes.register(provider, adapter_class(env.get(key_name), client=client), ROAD_POLICIES[provider])
        self.routes.register("KAKAO_TAXI", KakaoTaxiAdapter(env.get("KAKAO_REST_API_KEY"), client=client),
                             ROAD_POLICIES["KAKAO_TAXI"])

    def search(self, provider, query):
        try:
            adapter, _ = self.routes.resolve(provider)
        except KeyError:
            return self.unsupported()
        return adapter.fetch(query)

    @staticmethod
    def unsupported():
        code = ErrorCode.UNSUPPORTED_MODE
        return ApiResultDTO(ok=False, provider="PDAERO", error=ErrorDTO(code=code, message=ERROR_MESSAGES[code]),
                            fetched_at=datetime.now(UTC))
