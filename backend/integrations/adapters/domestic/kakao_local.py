from dataclasses import dataclass
from typing import Literal

from common.dto import CoordinateDTO, LocationDTO
from common.enums import ErrorCode, LocationType
from integrations.policies import ProviderPolicy

from .common import AdapterFailure, DomesticAdapter


# Kakao allows keeping the place ID and place URL (for linking to Kakao Map), not names, addresses or coordinates.
KAKAO_LOCAL_POLICY = ProviderPolicy(
    persist_fields=frozenset({"external_id", "map_url"}),
    display_fields=frozenset({"name", "address", "coordinate", "provider", "map_url"}),
    calculation_fields=frozenset({"coordinate"}),
)


@dataclass(frozen=True)
class LocalSearchQuery:
    text: str
    kind: Literal["keyword", "address"] = "keyword"
    page: int = 1
    size: int = 10
    coordinate: CoordinateDTO | None = None
    sort_distance: bool = False


class KakaoLocalAdapter(DomesticAdapter):
    provider = "KAKAO_LOCAL"

    def fetch_data(self, query, now):
        text = query.text.strip()
        max_sizes = {"keyword": 15, "address": 30}
        if (query.kind not in max_sizes or not text or len(text) > 200 or not 1 <= query.page <= 45
                or not 1 <= query.size <= max_sizes[query.kind]):
            raise AdapterFailure(ErrorCode.INVALID_REQUEST)
        url = f"https://dapi.kakao.com/v2/local/search/{query.kind}.json"
        params = {"query": text, "page": query.page, "size": query.size}
        if query.coordinate is not None and query.sort_distance:
            params.update(x=query.coordinate.longitude, y=query.coordinate.latitude, sort="distance")
        payload = self.client.request(url, params=params,
                                      headers={"Authorization": f"KakaoAK {self.key}"})
        rows = payload["documents"]
        if not isinstance(rows, list):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        return [self.normalize(row, query.kind) for row in rows], (
            ["KAKAO_LOCAL_MORE_RESULTS"] if (payload.get("meta") or {}).get("is_end") is False else []
        )

    def normalize(self, row, kind):
        address = row["address_name"]
        is_address = kind == "address"
        location = LocationDTO(
            name=address if is_address else row["place_name"],
            location_type=LocationType.ADDRESS if is_address else LocationType.PLACE,
            provider=self.provider, external_id=None if is_address else row["id"],
            address=address or None, country_code="KR", timezone="Asia/Seoul",
            coordinate=CoordinateDTO(longitude=row["x"], latitude=row["y"]),
        )
        if not location.name.strip() or (not is_address and not location.external_id):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        return location
