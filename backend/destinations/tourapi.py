"""Bounded TourAPI retrieval. Never log URLs (they contain the service key) or raw responses."""
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .catalog import TOURAPI_POLICY
from .city_names import STANDARD_CITY_NAMES
from integrations.policies import DataUse

BASE_URL = "https://apis.data.go.kr/B551011/KorService2/areaBasedList2"
CONTENT_TYPES = {"12": "ATTRACTION", "14": "CULTURE", "28": "LEISURE", "39": "FOOD"}
REGIONS = {"11": ("kr-seoul", "서울"), "26": ("kr-busan", "부산"), "27": ("kr-daegu", "대구"),
           "28": ("kr-incheon", "인천"), "29": ("kr-gwangju", "광주"), "30": ("kr-daejeon", "대전"),
           "31": ("kr-ulsan", "울산"), "36": ("kr-sejong", "세종")}
REGIONS = {code: (key, STANDARD_CITY_NAMES[key]) for code, (key, _) in REGIONS.items()}


class CollectionError(Exception):
    pass


class CollectionLimitError(CollectionError):
    """Upstream quota/rate limit. Stop the batch; don't retry through another key."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_page(key, region, content_type, page):
    params = {"serviceKey": unquote(key), "MobileOS": "ETC", "MobileApp": "Pdaero",
              "_type": "json", "numOfRows": 100, "pageNo": page, "arrange": "A",
              "lDongRegnCd": region, "contentTypeId": content_type}
    request = Request(BASE_URL + "?" + urlencode(params), headers={"User-Agent": "Pdaero/1.0"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            raw = response.read(8 * 1024 * 1024 + 1)
            if len(raw) > 8 * 1024 * 1024:
                raise CollectionError("TourAPI 응답 크기 제한을 초과했습니다.")
        payload = json.loads(raw)
        response = payload["response"]
        if str(response["header"]["resultCode"]) not in {"00", "0", "0000"}:
            raise CollectionError("TourAPI 요청이 거부되었습니다. 서비스 승인·키·호출 한도를 확인하세요.")
        body = response["body"]
        items = body.get("items") or {}
        rows = items.get("item", [])
        if isinstance(rows, dict):
            rows = [rows]
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError
        return rows, int(body["totalCount"])
    except HTTPError as exc:
        raise CollectionError(f"TourAPI HTTP 오류({exc.code}). 키·승인·한도를 확인하세요.") from None
    except (URLError, TimeoutError, OSError):
        raise CollectionError("TourAPI 연결 실패 또는 시간 초과입니다. 다시 시도해 주세요.") from None
    except (ValueError, TypeError, KeyError, AttributeError):
        raise CollectionError("TourAPI 응답 형식을 확인할 수 없습니다.") from None


def normalize_place(row, content_type):
    # Only factual, approved fields survive this boundary. Raw responses are never exported.
    external_id = str(row.get("contentid") or "").strip()
    name = str(row.get("title") or "").strip()
    address = " ".join(str(row.get(field) or "").strip() for field in ("addr1", "addr2")).strip()
    kind = str(row.get("contenttypeid") or content_type)
    if not external_id.isdigit() or not name or not address or kind not in CONTENT_TYPES or kind != content_type:
        return None
    if len(name) > 200 or len(address) > 500 or len(external_id) > 255:
        return None
    try:
        lat, lon = Decimal(str(row.get("mapy"))), Decimal(str(row.get("mapx")))
        if not lat.is_finite() or not lon.is_finite() or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        if lat == 0 and lon == 0:
            return None
        lat, lon = (value.quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN) for value in (lat, lon))
    except (InvalidOperation, ValueError, TypeError):
        return None
    values = {"external_id": external_id, "name": name, "category_code": CONTENT_TYPES[kind],
              "address": address, "latitude": str(lat), "longitude": str(lon)}
    if not all(TOURAPI_POLICY.allows(field, DataUse.PERSIST) for field in values):
        raise CollectionError("관광지 필드 저장 권한을 확인할 수 없습니다.")
    return values
