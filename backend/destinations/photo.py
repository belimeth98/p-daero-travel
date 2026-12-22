"""상세 화면용 TourAPI 대표 사진 실시간 조회. 응답과 사진 주소는 DB에 저장하지 않는다."""
import os

from django.core.cache import cache
from django.core.exceptions import ObjectDoesNotExist
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from .catalog import catalog_queryset
from .content import LICENSES, normalize_content, public_content
from .enrichment import CollectionError, tour_request
from .tourapi import CollectionLimitError

PHOTO_FIELDS = ('image_url', 'image_title', 'image_credit', 'image_license_code',
                'image_source_url', 'image_license', 'image_license_url')
CACHE_SECONDS = 60 * 60 * 6
LIMIT_PAUSE_SECONDS = 60 * 10
LIMIT_KEY = 'tourapi-photo-limit'


class PhotoThrottle(SimpleRateThrottle):
    """비로그인 방문자가 일일 호출 한도를 한꺼번에 쓰지 못하게 한다."""
    scope = 'destination-photo'
    rate = '30/min'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': self.get_ident(request)}


def source_id(place):
    try:
        identifier = place.content.source_external_id
    except ObjectDoesNotExist:
        identifier = place.external_id if place.provider == 'TOURAPI' else ''
    return identifier if identifier.isascii() and identifier.isdigit() else ''


def live_photo(identifier):
    """이용조건이 확인된 사진 필드만 돌려준다. 없거나 조회할 수 없으면 None."""
    cache_key = f'tourapi-photo:{identifier}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached or None
    key = os.environ.get('DATA_GO_KR_KEY', '').strip()
    if not key or cache.get(LIMIT_KEY):
        return None
    try:
        rows, _ = tour_request(key, 'detailCommon2', timeout=6, attempts=1,
                               contentId=identifier, numOfRows=1)
        if len(rows) != 1:
            return None
        values = normalize_content(rows[0], identifier, timezone.now(), include_description=False)
    except CollectionLimitError:
        cache.set(LIMIT_KEY, True, LIMIT_PAUSE_SECONDS)
        return None
    except (CollectionError, ValueError, TypeError):
        return None
    photo = {}
    if values['image_url']:
        photo = {name: values.get(name) for name in PHOTO_FIELDS}
        photo['image_license'], photo['image_license_url'] = LICENSES[values['image_license_code']]
    cache.set(cache_key, photo, CACHE_SECONDS)
    return photo or None


class DestinationPhoto(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PhotoThrottle]

    def get(self, request, pk):
        place = get_object_or_404(catalog_queryset(), pk=pk)
        # 저장해 둔 사진이 있는 장소는 그대로 두고 외부 호출을 하지 않는다.
        identifier = '' if public_content(place)['image_url'] else source_id(place)
        photo = live_photo(identifier) if identifier else None
        return Response(photo or dict.fromkeys(PHOTO_FIELDS))
