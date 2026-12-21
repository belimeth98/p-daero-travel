"""Join transient nearby places to official TAGO stop references, never inventing IDs."""
import math
import re
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from django.core.cache import cache

from common.enums import ErrorCode
from integrations.adapters.domestic.common import AdapterFailure
from integrations.adapters.domestic.kakao_local import KAKAO_LOCAL_POLICY, LocalSearchQuery
from integrations.adapters.domestic.tago import SERVICE_KEYS, TRAIN, EXPRESS_BUS, INTERCITY_BUS, DOMESTIC_FLIGHT, StopQuery
from integrations.policies import DataUse, ProviderPolicy

from .domestic import DomesticTransport


STOP_LOOKUP_POLICY = ProviderPolicy(cache_fields=frozenset({"cities", "stops"}), cache_ttl_seconds=21600)
_metadata_lock = Lock()
MODES = {"RAIL": (TRAIN,), "BUS": (EXPRESS_BUS, INTERCITY_BUS), "FLIGHT": (DOMESTIC_FLIGHT,)}
KEYWORDS = {"RAIL": "기차역", "BUS": "버스터미널", "FLIGHT": "공항"}
REGIONS = {"서울": "서울", "부산": "부산", "대구": "대구", "인천": "인천", "광주": "광주",
           "대전": "대전", "울산": "울산", "세종": "세종", "경기": "경기", "강원": "강원",
           "충북": "충청북", "충남": "충청남", "전북": "전북", "전남": "전남", "경북": "경상북",
           "경남": "경상남", "제주": "제주", "전라북": "전북", "전라남": "전남"}


def region_name(value):
    first = str(value or "").split()[0] if str(value or "").strip() else ""
    first = re.sub(r"(특별자치도|특별자치시|광역시|특별시|도)$", "", first)
    return REGIONS.get(first, first)


def normalized_name(value, mode):
    parts = re.sub(r"\([^)]*\)", "", str(value)).strip().split()
    name = parts[0] if parts else ""
    if mode == "RAIL":
        return name.removesuffix("역")
    if mode == "FLIGHT":
        return re.sub(r"(국제공항|공항)(국내선|국제선)?$", "", name)
    for suffix in ("종합버스터미널", "시외버스터미널", "고속버스터미널", "시외버스정류장", "버스터미널",
                   "종합터미널", "시외터미널", "고속터미널", "공용터미널", "터미널"):
        if name.endswith(suffix):
            return name[:-len(suffix)]
    return name


def straight_distance(start, end):
    lat1, lat2 = math.radians(start.latitude), math.radians(end.latitude)
    dlat = lat2 - lat1
    dlon = math.radians(end.longitude - start.longitude)
    value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return round(6371000 * 2 * math.asin(min(1, math.sqrt(value))))


def cached_metadata(key, field, loader):
    cache_key = "tago-stop-lookup-v2:" + key
    with _metadata_lock:
        value = cache.get(cache_key)
        if value is not None:
            return value
        value = loader()
        if STOP_LOOKUP_POLICY.allows(field, DataUse.CACHE, ttl_seconds=21600):
            cache.set(cache_key, value, timeout=21600)
        return value


def metadata_adapter(transport, service):
    adapter, _ = transport.routes.resolve(SERVICE_KEYS[service])
    if not adapter.key:
        raise AdapterFailure(ErrorCode.AUTH_ERROR)
    return adapter


def train_cities(transport):
    adapter = metadata_adapter(transport, TRAIN)
    def load():
        rows, warnings = adapter.rows("GetCtyCodeList", {})
        if warnings:
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        return [{"code": str(row["citycode"]), "name": str(row["cityname"])} for row in rows]
    return cached_metadata("train-cities", "cities", load)


def stop_list(transport, service, city_code="", city_name=""):
    adapter = metadata_adapter(transport, service)
    def load():
        result = adapter.lookup(StopQuery(city_code=city_code))
        if not result.ok:
            raise AdapterFailure(result.error.code)
        if "TAGO_RESULTS_TRUNCATED" in result.warnings:
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        return [{"name": stop.name, "external_id": stop.external_id, "service_provider": SERVICE_KEYS[service],
                 "city_name": stop.city_name or city_name, "location_type": str(service.location_type)} for stop in result.data]
    return cached_metadata(SERVICE_KEYS[service] + ":" + city_code, "stops", load)


def nearby_stops(mode, coordinate, *, transport=None):
    if mode not in MODES:
        raise AdapterFailure(ErrorCode.INVALID_REQUEST)
    if not KAKAO_LOCAL_POLICY.allows("coordinate", DataUse.CALCULATE):
        raise AdapterFailure(ErrorCode.UNSUPPORTED_MODE)
    transport = transport if transport is not None else DomesticTransport()
    places, more = [], False
    for page in (1, 2):
        result = transport.search_locations(LocalSearchQuery(KEYWORDS[mode], kind="keyword", page=page, size=15,
                                                           coordinate=coordinate, sort_distance=True))
        if not result.ok:
            raise AdapterFailure(result.error.code)
        places.extend(place for place in result.data if place.coordinate is not None)
        more = "KAKAO_LOCAL_MORE_RESULTS" in result.warnings
        if not more:
            break
    if not places:
        return [], []
    failures, references = [], []
    if mode == "RAIL":
        regions = {region_name(place.address) for place in places}
        cities = [city for city in train_cities(transport) if region_name(city["name"]) in regions]
        tasks = [(TRAIN, city["code"], city["name"]) for city in cities]
    else:
        tasks = [(service, "", "") for service in MODES[mode]]
    def load(task):
        try:
            return stop_list(transport, *task), None
        except AdapterFailure as exc:
            return [], exc.error.code
    with ThreadPoolExecutor(max_workers=4) as pool:
        for stops, failure in pool.map(load, tasks):
            references.extend(stops)
            if failure:
                failures.append(failure)
    if failures and not references:
        raise AdapterFailure(failures[0])
    matches = {}
    for place in places:
        wanted = normalized_name(place.name, mode)
        candidates = [stop for stop in references if normalized_name(stop["name"], mode) == wanted
                      and (not stop["city_name"] or region_name(stop["city_name"]) == region_name(place.address))]
        # Exact duplicate bus labels may have multiple official route codes.
        # Preserve these as separate selectable references. Different labels that
        # collapse during normalization, and ambiguous rail/airport stops, remain excluded.
        for service in MODES[mode]:
            same_service = [stop for stop in candidates if stop["service_provider"] == SERVICE_KEYS[service]]
            if not same_service:
                continue
            if len(same_service) > 1 and (mode != "BUS" or len({stop["name"] for stop in same_service}) != 1):
                continue
            distance = straight_distance(coordinate, place.coordinate)
            if distance > (150000 if mode == "FLIGHT" else 80000):
                continue
            for stop in same_service:
                key = stop["service_provider"], stop["external_id"]
                record = {"name": stop["name"], "external_id": stop["external_id"], "provider": "TAGO",
                          "service_provider": stop["service_provider"], "location_type": stop["location_type"],
                          "address": place.address, "distance_m": distance}
                if key not in matches or distance < matches[key]["distance_m"]:
                    matches[key] = record
    ordered = sorted(matches.values(), key=lambda stop: (stop["distance_m"], stop["service_provider"], stop["name"], stop["external_id"]))
    warnings = (["TAGO_PARTIAL_LOOKUP"] if failures else []) + (["NEARBY_SEARCH_LIMITED"] if more else [])
    return ordered[:6], warnings
