import os
from datetime import UTC, datetime

from common.dto import ApiResultDTO, ErrorDTO
from common.enums import ErrorCode
from integrations.adapters.domestic.common import ERROR_MESSAGES
from integrations.adapters.domestic.kakao_local import KAKAO_LOCAL_POLICY, KakaoLocalAdapter
from integrations.adapters.domestic.kakao_transit import KakaoTransitAdapter
from integrations.adapters.domestic.road import ROAD_POLICIES, KakaoMobilityAdapter, KakaoTaxiAdapter, OdsayTransitAdapter, TmapWalkingAdapter
from integrations.adapters.domestic.tago import (
    DOMESTIC_FLIGHT, EXPRESS_BUS, INTERCITY_BUS, TAGO_POLICY, TRAIN, TagoAdapter,
)
from integrations.registry import AdapterRegistry



TAGO_ROUTES = {
    "TAGO_TRAIN": TRAIN,
    "TAGO_EXPRESS_BUS": EXPRESS_BUS,
    "TAGO_INTERCITY_BUS": INTERCITY_BUS,
    "TAGO_DOMESTIC_FLIGHT": DOMESTIC_FLIGHT,
}


class DomesticTransport:
    """Provider-specific queries used by the domestic route service."""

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
        for provider, service in TAGO_ROUTES.items():
            self.routes.register(provider, TagoAdapter(env.get("DATA_GO_KR_KEY"), service, client=client), TAGO_POLICY)
        self.places = AdapterRegistry()
        self.places.register(
            KakaoLocalAdapter.provider, KakaoLocalAdapter(env.get("KAKAO_REST_API_KEY"), client=client),
            KAKAO_LOCAL_POLICY,
        )

    def search_locations(self, query):
        adapter, _ = self.places.resolve(KakaoLocalAdapter.provider)
        return adapter.fetch(query)

    def lookup(self, provider, query):
        if provider not in TAGO_ROUTES:
            return self.unsupported()
        adapter, _ = self.routes.resolve(provider)
        return adapter.lookup(query)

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
