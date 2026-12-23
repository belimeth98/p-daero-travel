"""Reviewed TourAPI and Wikimedia descriptions and licensed public image URLs. Never export to AI."""
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Case, F, IntegerField, Q, Value, When

from integrations.policies import DataUse, ProviderPolicy
from . import wikimedia

SOURCE_URL = 'https://www.data.go.kr/data/15101578/openapi.do'
LICENSES = {
    'Type1': ('공공누리 제1유형 · 출처표시', 'https://www.kogl.or.kr/info/licenseType1.do'),
    'Type3': ('공공누리 제3유형 · 출처표시·변경금지', 'https://www.kogl.or.kr/info/licenseType3.do'),
}
CONTENT_FIELDS = frozenset({'description', 'description_source_url', 'description_checked_at',
    'image_url', 'image_title', 'image_credit', 'image_license_code', 'image_source_url', 'image_checked_at'})
CONTENT_POLICY = ProviderPolicy(persist_fields=CONTENT_FIELDS, display_fields=CONTENT_FIELDS)
# Computed from the provider and licence code, not stored.
DESCRIPTION_CREDIT_FIELDS = ('description_attribution', 'description_license', 'description_license_url')


class DescriptionParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.blocked = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'iframe', 'object', 'template'):
            self.blocked.append(tag)
        elif not self.blocked and tag in ('br', 'p', 'div', 'li'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if self.blocked and tag == self.blocked[-1]:
            self.blocked.pop()
        elif not self.blocked and tag in ('p', 'div', 'li'):
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.blocked:
            self.parts.append(data)


def description_text(value):
    if not isinstance(value, str):
        return ''
    parser = DescriptionParser()
    parser.feed(value)
    text = '\n'.join(' '.join(line.split()) for line in ''.join(parser.parts).splitlines())
    text = re.sub(r'\n{3,}', '\n\n', text).strip()
    # Keep the complete approved description; don't invent or silently truncate the text.
    return text if len(text) <= 20000 else ''


def image_url(value):
    if not isinstance(value, str) or len(value) > 1000:
        return ''
    try:
        parts = urlsplit(value.strip())
        if (parts.scheme not in ('http', 'https') or parts.hostname != 'tong.visitkorea.or.kr'
                or parts.port is not None or parts.username or parts.password or parts.query or parts.fragment
                or not parts.path.startswith('/cms/resource/')
                or not re.search(r'\.(?:jpe?g|png|webp)$', parts.path, re.I)):
            return ''
        return urlunsplit(('https', parts.netloc, parts.path, '', ''))
    except ValueError:
        return ''


def normalize_content(row, expected_id, checked_at, *, include_description=True):
    if not isinstance(row, dict) or str(row.get('contentid')) != expected_id:
        raise ValueError('TourAPI content identity mismatch')
    result = {'provider': 'TOURAPI', 'source_external_id': expected_id}
    if include_description:
        result.update(description=description_text(row.get('overview', '')),
                      description_source_url=SOURCE_URL, description_checked_at=checked_at)
    code = row.get('cpyrhtDivCd')
    url = image_url(row.get('firstimage')) if code in LICENSES else ''
    result.update(image_url=url, image_title=str(row.get('title') or '')[:200] if url else '',
                  image_credit='한국관광공사 TourAPI' if url else '',
                  image_license_code=code if url else '', image_source_url=url,
                  image_checked_at=checked_at)
    return result


def public_content(place):
    empty = {key: None for key in CONTENT_FIELDS}
    empty.update(image_license=None, image_license_url=None, **dict.fromkeys(DESCRIPTION_CREDIT_FIELDS))
    try:
        content = place.content
    except ObjectDoesNotExist:
        return empty
    wiki = content.provider == wikimedia.PROVIDER
    if not wiki and (content.provider != 'TOURAPI' or not content.source_external_id.isdigit()):
        return empty
    result = dict(empty)
    result.update({key: getattr(content, key) if CONTENT_POLICY.allows(key, DataUse.DISPLAY) else None
                   for key in CONTENT_FIELDS})
    valid_description = (content.description_source_url.startswith(wikimedia.WIKIPEDIA_PAGE) if wiki
                         else content.description_source_url == SOURCE_URL)
    if not valid_description:
        for key in ('description', 'description_source_url', 'description_checked_at'):
            result[key] = None
    elif result['description']:
        if wiki:
            result['description_attribution'] = '한국어 위키백과 (첫 문단 발췌)'
            result['description_license'], result['description_license_url'] = wikimedia.DESCRIPTION_LICENSE
        else:
            result['description_attribution'] = '한국관광공사 TourAPI'
    if wiki:
        valid_image = (content.image_license_code in wikimedia.LICENSES
                       and wikimedia.image_url(content.image_url) == content.image_url
                       and content.image_source_url.startswith(wikimedia.COMMONS_PAGE))
    else:
        valid_image = (content.image_license_code in LICENSES and image_url(content.image_url) == content.image_url
                       and content.image_source_url == content.image_url)
    if not valid_image or not content.image_url or not content.image_credit:
        for key in ('image_url', 'image_title', 'image_credit', 'image_license_code', 'image_source_url'):
            result[key] = None
    elif wiki:
        result['image_license'] = content.image_license_code
        result['image_license_url'] = wikimedia.LICENSES[content.image_license_code]
    else:
        result['image_license'], result['image_license_url'] = LICENSES[content.image_license_code]
    return result


def with_display_readiness(queryset):
    """Order the catalog presentation by displayable content, never AI/quality scores.

    Mirror the public projection's source/license checks. Unapproved content must
    not gain a display advantage merely because a stored URL is non-empty.
    """
    reviewed = Q(content__provider='TOURAPI', content__source_external_id__regex=r'\A[0-9]+\Z')
    image = reviewed & Q(
        content__image_license_code__in=LICENSES,
        content__image_url__regex=r'\A(?=.{1,1000}\Z)https://tong\.visitkorea\.or\.kr/cms/resource/[^\s?#]+\.(?i:jpe?g|png|webp)\Z',
        content__image_source_url=F('content__image_url'),
    ) & ~Q(content__image_credit='')
    description = reviewed & Q(content__description_source_url=SOURCE_URL, content__description__regex=r'\S')
    wiki = Q(content__provider=wikimedia.PROVIDER)
    image |= wiki & Q(
        content__image_license_code__in=wikimedia.LICENSES,
        content__image_url__regex=wikimedia.IMAGE_PATTERN,
        content__image_source_url__startswith=wikimedia.COMMONS_PAGE,
    ) & ~Q(content__image_credit='')
    description |= wiki & Q(content__description_source_url__startswith=wikimedia.WIKIPEDIA_PAGE,
                            content__description__regex=r'\S')
    return queryset.annotate(
        display_image=Case(When(image, then=Value(1)), default=Value(0), output_field=IntegerField()),
        display_description=Case(When(description, then=Value(1)), default=Value(0), output_field=IntegerField()),
    ).annotate(display_readiness=F('display_image') + F('display_description'))
