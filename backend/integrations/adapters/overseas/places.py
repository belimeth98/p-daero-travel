"""Read-only Google Places (New) requests. Results stay inside the service boundary."""
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from common.dto import CoordinateDTO, LocationDTO, PlaceDTO, PlaceAttributionDTO
from common.enums import ErrorCode, LocationType
from integrations.adapters.domestic.common import AdapterFailure, DomesticAdapter
from integrations.policies import ProviderPolicy

COUNTRIES = frozenset({"US", "JP", "AU", "IT", "CH", "SG", "TW", "VN"})
PLACE_POLICY = ProviderPolicy(persist_fields=frozenset({"external_id"}),
                             display_fields=frozenset({"name", "address", "provider", "map_url", "attributions"}))
FIELDS = ("id", "displayName", "formattedAddress", "location", "types", "primaryType", "addressComponents", "attributions")


def place_attributions(rows):
    if not isinstance(rows, list):
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    results = []
    for row in rows:
        uri = row.get("providerUri")
        if uri:
            try:
                parts = urlsplit(uri)
                if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
                    uri = None
            except ValueError:
                uri = None
        results.append(PlaceAttributionDTO(provider=row["provider"], provider_uri=uri or None))
    return results


@dataclass(frozen=True)
class PlaceQuery:
    country_code: str
    text: str = ""
    center: CoordinateDTO | None = None
    radius_m: int = 1000
    limit: int = 10
    place_id: str = ""
    language_code: str = "ko"


def valid_place_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,255}", value) is not None


def normalize_place(row, now):
    identifier = row["id"]
    name = row["displayName"]["text"].strip()
    if not valid_place_id(identifier) or not name:
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    country = city = None
    for part in row.get("addressComponents", []):
        if "country" in part["types"]:
            country = part["shortText"]
        if "locality" in part["types"]:
            city = part.get("longText")
    location = LocationDTO(
        name=name, location_type=LocationType.PLACE, provider="GOOGLE_PLACES", external_id=identifier,
        country_code=country, city_name=city, address=row.get("formattedAddress"),
        coordinate=CoordinateDTO.model_validate(row["location"]) if "location" in row else None,
    )
    return PlaceDTO(provider=location.provider, external_id=identifier, location=location,
                    category=row.get("primaryType"), source_categories=row.get("types", []),
                    attributions=place_attributions(row.get("attributions", [])), fetched_at=now)


class GooglePlacesAdapter(DomesticAdapter):
    # Reuse the project's existing JSON transport and safe ApiResultDTO error boundary.
    provider = "GOOGLE_PLACES"
    countries = COUNTRIES
    url = "https://places.googleapis.com/v1/places"

    def fetch_data(self, query, now):
        if query.country_code not in self.countries:
            raise AdapterFailure(ErrorCode.INVALID_REQUEST)
        if query.language_code not in ('ko', 'en', 'ja', 'zh-TW'):
            raise AdapterFailure(ErrorCode.INVALID_REQUEST)
        text = query.text.strip()
        if (sum([bool(text), query.center is not None, bool(query.place_id)]) != 1
                or type(query.limit) is not int or not 1 <= query.limit <= 20 or len(text) > 200):
            raise AdapterFailure(ErrorCode.INVALID_REQUEST)
        params = {}
        body = None
        if query.place_id:
            if not valid_place_id(query.place_id):
                raise AdapterFailure(ErrorCode.INVALID_REQUEST)
            url = self.url + "/" + query.place_id
            params = {"languageCode": query.language_code}
        elif text:
            url = self.url + ":searchText"
            body = {"textQuery": text, "languageCode": query.language_code, "regionCode": query.country_code,
                    "pageSize": query.limit}
        else:
            if type(query.radius_m) is not int or not 1 <= query.radius_m <= 50000:
                raise AdapterFailure(ErrorCode.INVALID_REQUEST)
            url = self.url + ":searchNearby"
            circle = {"center": query.center.model_dump(), "radius": query.radius_m}
            body = {"languageCode": query.language_code, "maxResultCount": query.limit, "locationRestriction": {"circle": circle}}
        prefix = "" if query.place_id else "places."
        headers = {"X-Goog-Api-Key": self.key, "X-Goog-FieldMask": ",".join(prefix + name for name in FIELDS)}
        payload = self.client.request(url, params=params, headers=headers, body=body)
        if "error" in payload:
            raise AdapterFailure(ErrorCode.UPSTREAM_ERROR)
        rows = [payload] if query.place_id else payload.get("places", [] if not payload else None)
        if not isinstance(rows, list):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        results = []
        warnings = []
        for row in rows:
            place = normalize_place(row, now)
            if query.place_id and place.external_id != query.place_id:
                raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
            # regionCode is only a bias. Never label an out-of-country result as local.
            if place.location.country_code == query.country_code:
                results.append(place)
            elif "COUNTRY_NOT_MATCHED" not in warnings:
                warnings.append("COUNTRY_NOT_MATCHED")
        return results, warnings
