"""Transient domestic address lookup. No provider results are persisted or cached."""
from integrations.adapters.domestic.kakao_local import KAKAO_LOCAL_POLICY, LocalSearchQuery
from integrations.policies import DataUse

from .domestic import DomesticTransport


def search_locations(text, *, transport=None):
    transport = transport if transport is not None else DomesticTransport()
    result = transport.search_locations(LocalSearchQuery(text=text, kind="address", size=8))
    # A street/lot address has priority. Only an empty successful lookup falls back
    # to names such as stations, hotels and attractions; outages are not empty results.
    if result.ok and not result.data:
        result = transport.search_locations(LocalSearchQuery(text=text, kind="keyword", size=8))
    return result


def public_locations(result):
    fields = ("name", "address", "coordinate", "provider")
    if not KAKAO_LOCAL_POLICY.allows("coordinate", DataUse.CALCULATE):
        return []
    return [
        {field: value for field, value in place.model_dump(mode="json", include=set(fields)).items()
         if KAKAO_LOCAL_POLICY.allows(field, DataUse.DISPLAY)}
        for place in result.data or []
        if place.coordinate is not None
    ]
