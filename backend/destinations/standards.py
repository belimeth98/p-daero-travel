"""Basic factual fields from the two data.go.kr national standard datasets."""
import hashlib
import re
import unicodedata
from decimal import Decimal, InvalidOperation

# Address prefix, city key suffix, and a coarse geographic sanity check (south, north, west, east).
CITIES = {
    "서울특별시": ("seoul", 37.4, 37.72, 126.75, 127.2),
    "부산광역시": ("busan", 34.9, 35.4, 128.7, 129.35),
    "대구광역시": ("daegu", 35.55, 36.35, 128.3, 128.95),
    "인천광역시": ("incheon", 37, 38, 124.5, 126.85),
    "광주광역시": ("gwangju", 35, 35.3, 126.6, 127.05),
    "대전광역시": ("daejeon", 36.15, 36.51, 127.2, 127.6),
    "울산광역시": ("ulsan", 35.3, 35.75, 128.95, 129.5),
    "세종특별자치시": ("sejong", 36.4, 36.8, 127.1, 127.5),
    "제주특별자치도 제주시": ("jeju", 33.27, 34, 126.1, 127),
    "제주특별자치도 서귀포시": ("seogwipo", 33.1, 33.5, 126.1, 127),
    "강원특별자치도 강릉시": ("gangneung", 37.45, 38, 128.55, 129.15),
    "강원특별자치도 춘천시": ("chuncheon", 37.63, 38.1, 127.45, 128.05),
    "경상북도 경주시": ("gyeongju", 35.6, 36.1, 128.9, 129.55),
    "경상남도 거제시": ("geoje", 34.65, 35.1, 128.45, 128.85),
    "경상남도 진주시": ("jinju", 35.05, 35.4, 127.8, 128.35),
    "경기도 용인시": ("yongin", 37.05, 37.4, 127, 127.45),
    "경기도 수원시": ("suwon", 37.2, 37.4, 126.9, 127.2),
    "전북특별자치도 전주시": ("jeonju", 35.7, 35.95, 126.95, 127.3),
}
TYPES = {"KR_TOURIST_SITE": "ATTRACTION", "KR_MUSEUM": "CULTURE"}


def text(value):
    return " ".join(unicodedata.normalize("NFC", str(value or "")).split())


def fingerprint(value):
    return re.sub(r"[\W_]", "", text(value).casefold())


def local_id(name, address):
    # The standards don't assign stable site IDs. Never pass these keys to TourAPI.
    return hashlib.sha256(f"{fingerprint(name)}|{fingerprint(address)}".encode()).hexdigest()[:24]


def normalize(row, provider):
    if provider == "KR_MUSEUM":
        name = text(row.get("FCLTY_NM") or row.get("시설명"))
    else:
        name = text(row.get("TRRSRT_NM") or row.get("관광지명"))
    if not fingerprint(name) or any(word in name for word in ("폐관", "폐업", "휴관", "조성중", "미개관")):
        return None
    address = (text(row.get("RDNMADR") or row.get("소재지도로명주소"))
               or text(row.get("LNMADR") or row.get("소재지지번주소")))
    prefix = next((p for p in CITIES if address.startswith(p + " ")), None)
    if not prefix or len(address.split()) < 3:
        return None
    key, south, north, west, east = CITIES[prefix]
    try:
        lat = Decimal(text(row.get("LATITUDE") or row.get("위도"))).quantize(Decimal("0.000001"))
        lng = Decimal(text(row.get("LONGITUDE") or row.get("경도"))).quantize(Decimal("0.000001"))
        if not (south <= lat <= north and west <= lng <= east):
            return None
    except InvalidOperation:
        return None
    return prefix, {"provider": provider, "city": ["KR", "kr-" + key], "name": name,
                    "external_id": local_id(name, address), "address": address,
                    "latitude": str(lat), "longitude": str(lng), "category_code": TYPES[provider]}
