"""Request-only place projections; persistence is limited to permitted identifiers."""
from urllib.parse import quote, urlencode
from rest_framework.response import Response
from common.exceptions import error_payload
from .policies import DataUse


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
    registration = provider == "GOOGLE_PLACES" and policy.allows("external_id", DataUse.PERSIST)
    reference = {"google_place_id": place.external_id} if registration else {
        "registration_unavailable_reason": "현재 데이터 정책상 카카오 장소 ID와 상세 정보는 저장할 수 없어요."
    }
    return {"source": provider, "selectable": registration, **reference, **{
        key: value for key, value in values.items() if policy.allows(key, DataUse.DISPLAY)
    }}


