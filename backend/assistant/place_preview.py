"""상담 답변에 표시한 장소의 미리보기. TourAPI 응답과 사진 주소는 DB에 저장하지 않는다."""
import os
import re

from django.core.cache import cache
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from destinations.catalog import catalog_queryset, public_place
from destinations.content import DESCRIPTION_CREDIT_FIELDS, LICENSES, normalize_content
from destinations.enrichment import CollectionError, plain, tour_request
from destinations.photo import LIMIT_KEY, LIMIT_PAUSE_SECONDS, PHOTO_FIELDS, source_id
from destinations.tourapi import CollectionLimitError

from .models import ChatMessage
from .views import PrivateChatView
from .place_matching import city_aliases, find_catalog_place, key

CACHE_SECONDS = 60 * 60 * 6
SUMMARY_LENGTH = 160


class PreviewThrottle(SimpleRateThrottle):
    scope = 'place-preview'
    rate = '40/min'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': request.user.pk}


def normalized(name):
    """'수원 화성 [유네스코 세계유산]'과 '수원화성'을 같은 이름으로 본다."""
    return ''.join(re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', str(name)).split()).casefold()


def short_city(name):
    return re.sub(r'(?:특별자치시|특별시|광역시|시|군|구)$', '', name.split()[-1])


def same_place(title, query, city):
    title, query, city = normalized(title), normalized(query), normalized(city)
    # Exact names only (the city prefix is optional): '수원화성' is not '수원화성박물관'.
    return bool(title) and (title == query or title == city + query or city + title == query)


def tour_rows(operation, **params):
    key = os.environ.get('DATA_GO_KR_KEY', '').strip()
    if not key or cache.get(LIMIT_KEY):
        return None
    try:
        return tour_request(key, operation, timeout=6, attempts=1, **params)[0]
    except CollectionLimitError:
        cache.set(LIMIT_KEY, True, LIMIT_PAUSE_SECONDS)
    except (CollectionError, ValueError, TypeError):
        pass
    return None


def live_content(identifier):
    cache_key = f'tourapi-preview:{identifier}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    rows = tour_rows('detailCommon2', contentId=identifier, numOfRows=1)
    if rows is None or len(rows) != 1:
        return {}
    try:
        values = normalize_content(rows[0], identifier, timezone.now())
    except (ValueError, TypeError):
        return {}
    content = {'description': values['description']}
    if values['image_url']:
        content.update({field: values.get(field) for field in PHOTO_FIELDS})
        content['image_license'], content['image_license_url'] = LICENSES[values['image_license_code']]
    cache.set(cache_key, content, CACHE_SECONDS)
    return content


def search_content(query, city):
    """(TourAPI 내용) 도시 주소와 이름이 모두 맞는 한 건만 사용한다."""
    cache_key = f'tourapi-search:{normalized(city)}:{normalized(query)}'
    identifier = cache.get(cache_key)
    if identifier is None:
        # TourAPI writes '수원 화성' where people write '수원화성', so try the spaced form too.
        spaced = [f'{city} {query[len(city):].strip()}'] if query.startswith(city) and len(query) > len(city) else []
        identifier = ''
        for keyword in dict.fromkeys([query, *spaced]):
            rows = tour_rows('searchKeyword2', keyword=keyword, numOfRows=30)
            if rows is None:
                return None
            identifier = next((str(row.get('contentid')) for row in rows if isinstance(row, dict)
                               and city in plain(row.get('addr1'), 500)
                               and same_place(plain(row.get('title'), 200), query, city)), '')
            if identifier:
                break
        cache.set(cache_key, identifier, CACHE_SECONDS)
    return live_content(identifier) if identifier.isdigit() else None


def summary(text):
    text = ' '.join((text or '').split())
    if len(text) <= SUMMARY_LENGTH:
        return text
    return text[:SUMMARY_LENGTH].rsplit(' ', 1)[0] + '…'


def context_city(trip, visits, name):
    """Use saved location context; never guess the first city in a mixed trip."""
    cities = {visit.city_id: visit.city for visit in visits}
    ids = set(trip.itineraries.filter(title=name).values_list('city_id', flat=True)) & cities.keys()
    if not ids:
        ids = {change['manual_place'].get('city_id')
               for candidates in trip.ai_proposals.order_by('-pk').values_list('candidates', flat=True)[:5]
               for candidate in candidates for change in candidate.get('changes', [])
               if (change.get('manual_place') or {}).get('name') == name} & cities.keys()
    if not ids:
        ids = {city_id for city_id, city in cities.items()
               if any(key(name).startswith(alias) for alias in city_aliases(city))}
    if len(ids) == 1:
        return cities[next(iter(ids))]
    if len(cities) == 1:
        return next(iter(cities.values()))
    return None


def preview(trip, name):
    visits = list(trip.cities.select_related('city').order_by('visit_order'))
    context = context_city(trip, visits, name)
    countries = {visit.city.country_id for visit in visits}
    country = context.country_id if context else next(iter(countries)) if len(countries) == 1 else None
    result = {'name': name, 'found': False, 'destination_id': None, 'category_code': None,
              'country_code': country, 'city_name': context.name_ko if context else '',
              'description': '', 'description_source_url': None,
              **dict.fromkeys(DESCRIPTION_CREDIT_FIELDS), **dict.fromkeys(PHOTO_FIELDS)}
    for visit in visits:
        if context and visit.city_id != context.pk:
            continue
        rows = catalog_queryset().filter(city_id=visit.city_id)
        place = find_catalog_place(rows, name)
        if place is None:
            continue
        data = public_place(place)
        result.update(found=True, destination_id=place.pk, category_code=place.category_code,
                      country_code=data['country_code'], city_name=visit.city.name_ko,
                      description=data.get('description') or '',
                      **{field: data.get(field) for field in ('description_source_url', *DESCRIPTION_CREDIT_FIELDS)},
                      **{field: data.get(field) for field in PHOTO_FIELDS})
        identifier = source_id(place)
        if identifier and not (result['description'] and result['image_url']):
            live = live_content(identifier)
            result['description'] = result['description'] or live.get('description', '')
            if not result['image_url'] and live.get('image_url'):
                result.update({field: live[field] for field in PHOTO_FIELDS})
        break
    else:
        for visit in visits:
            if country != 'KR' or visit.city.country_id != 'KR' or (context and visit.city_id != context.pk):
                continue
            content = search_content(name, short_city(visit.city.name_ko))
            if content:
                result.update(found=True, country_code='KR', city_name=visit.city.name_ko,
                              category_code='ATTRACTION', **content)
                break
    result['description'] = summary(result['description'])
    return result


def shown_to_user(session, name):
    if ChatMessage.objects.filter(session=session, role__iexact='ASSISTANT', content__contains=f'[[{name}]]').exists():
        return True
    if session.trip.itineraries.filter(title=name).exists():
        return True
    return any(change.get('manual_place', {}).get('name') == name
               for candidates in session.trip.ai_proposals.order_by('-pk').values_list('candidates', flat=True)[:5]
               for candidate in candidates for change in candidate.get('changes', [])
               if change.get('manual_place'))


class PlacePreviewInput(serializers.Serializer):
    name = serializers.RegexField(r'^[^\[\]]+$', max_length=60)


class PlacePreviewView(PrivateChatView):
    throttle_classes = [PreviewThrottle]

    def get(self, request, pk):
        session = get_object_or_404(self.sessions().select_related('trip'), pk=pk, trip__user=request.user)
        payload = PlacePreviewInput(data=request.query_params)
        payload.is_valid(raise_exception=True)
        name = payload.validated_data['name']
        # Only names the assistant marked or this trip\'s schedule shows; this is not a general search proxy.
        if not shown_to_user(session, name):
            raise Http404
        return Response(preview(session.trip, name))
