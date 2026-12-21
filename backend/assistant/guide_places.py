"""DB-first lookup with request-only Kakao / Google place previews."""
import os
from urllib.parse import quote, urlencode

from rest_framework import serializers
from rest_framework.response import Response

from common.exceptions import error_payload
from integrations.adapters.domestic.kakao_local import KAKAO_LOCAL_POLICY, KakaoLocalAdapter, LocalSearchQuery
from integrations.adapters.overseas.places import COUNTRIES, PLACE_POLICY, GooglePlacesAdapter, PlaceQuery
from integrations.policies import DataUse

from .chat import redact_private_text
from .guide import GuideConflict, RevisionInput, current_guide, place_rows
from .proposal_views import PrivateProposalView


class SearchInput(RevisionInput):
    query = serializers.CharField(min_length=2, max_length=120, trim_whitespace=True)
    city_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)


def search_error(provider, status, code, message, setting=None):
    payload = error_payload(status, error=(code, message))
    payload.update(source=provider, results=[])
    if setting:
        payload["error"]["setting"] = setting
    return Response(payload, status=status)


def preview(place, provider, policy):
    location = place if provider == "KAKAO_LOCAL" else place.location
    # Display-only projection: no cache, database write or LLM export.
    values = {"name": location.name, "address": location.address, "provider": provider}
    if provider == "KAKAO_LOCAL":
        values["map_url"] = "https://map.kakao.com/link/search/" + quote(location.name, safe="")
        values["attributions"] = []
    else:
        values["map_url"] = "https://www.google.com/maps/search/?" + urlencode({
            "api": 1, "query": location.name, "query_place_id": place.external_id,
        })
        values["attributions"] = [row.model_dump() for row in place.attributions]
    return {"source": provider, "selectable": False, **{
        key: value for key, value in values.items() if policy.allows(key, DataUse.DISPLAY)
    }}


class GuidePlaceSearchView(PrivateProposalView):
    def post(self, request, tid):
        trip = self.get_trip()
        payload = SearchInput(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        guide = current_guide(trip)
        revision = guide.revision if guide else 0
        if revision != values["expected_revision"]:
            raise GuideConflict()
        if not guide or guide.step != 1 or guide.purpose != "GENERATE" or guide.paused or guide.finished:
            raise serializers.ValidationError("장소 선택 단계에서 검색해 주세요.")
        visits = trip.cities.select_related("city").filter(city__is_enabled=True, city__country__is_enabled=True)
        if "city_id" in values:
            visits = visits.filter(city_id=values["city_id"])
        visit = visits.order_by("visit_order").first()
        if visit is None:
            raise serializers.ValidationError({"city_id": "현재 여행의 방문 도시를 선택해 주세요."})
        city = visit.city
        query = redact_private_text(values["query"])
        rows = place_rows(trip, request.user, query=query, city_id=city.pk)
        if rows:
            return Response({"source": "DB", "results": rows, "search_city_id": city.pk})
        text = f"{city.name_ko} {query}"
        if len(text) > 200:
            raise serializers.ValidationError({"query": "도시 이름을 포함해 200자 이내로 검색해 주세요."})
        if city.country_id == "KR":
            provider, setting, policy = "KAKAO_LOCAL", "KAKAO_REST_API_KEY", KAKAO_LOCAL_POLICY
            result = KakaoLocalAdapter(os.environ.get(setting)).fetch(LocalSearchQuery(text, size=10))
        elif city.country_id in COUNTRIES:
            provider, setting, policy = "GOOGLE_PLACES", "GOOGLE_MAPS_SERVER_KEY", PLACE_POLICY
            result = GooglePlacesAdapter(os.environ.get(setting)).fetch(PlaceQuery(city.country_id, text=text, limit=10))
        else:
            return search_error("UNSUPPORTED", 400, "PLACE_SEARCH_UNSUPPORTED", "이 국가의 실시간 장소 검색은 아직 지원하지 않아요.")
        latest_trip = self.get_trip()
        latest = current_guide(latest_trip)
        if (latest.revision if latest else 0) != revision or latest_trip.plan_version != trip.plan_version:
            raise GuideConflict()
        if not result.ok:
            code = result.error.code
            status = {"AUTH_ERROR": 503, "RATE_LIMITED": 429, "UPSTREAM_TIMEOUT": 504}.get(code, 502)
            label = "카카오" if provider == "KAKAO_LOCAL" else "Google Maps"
            message = {
                "AUTH_ERROR": f"{label} 장소 검색의 API 키 또는 사용 권한을 확인해 주세요.",
                "RATE_LIMITED": f"{label} 장소 검색 한도에 도달했어요. 잠시 후 다시 시도해 주세요.",
                "UPSTREAM_TIMEOUT": f"{label} 응답이 늦어지고 있어요. 다시 검색해 주세요.",
            }.get(code, f"{label} 장소 검색을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")
            return search_error(provider, status, code, message, setting if code == "AUTH_ERROR" else None)
        return Response({
            "source": provider, "results": [preview(row, provider, policy) for row in result.data],
            "fetched_at": result.fetched_at.isoformat(), "search_city_id": city.pk, "search_city_name": city.name_ko,
            "attribution": "카카오맵" if provider == "KAKAO_LOCAL" else "Google Maps",
            "notice": "실시간 조회 결과예요. 인근 도시가 포함될 수 있으니 주소를 확인해 주세요. "
                      "외부 결과는 조회용이며 일정에 자동 저장되지 않아요.",
        })
