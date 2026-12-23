"""Korean Wikipedia intros and freely licensed Commons photos for Wikidata places. Never export to AI."""
import html
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, build_opener

PROVIDER = 'WIKIMEDIA'
WIKIPEDIA_PAGE = 'https://ko.wikipedia.org/wiki/'
COMMONS_PAGE = 'https://commons.wikimedia.org/wiki/File:'
DESCRIPTION_LICENSE = ('CC BY-SA 4.0', 'https://creativecommons.org/licenses/by-sa/4.0/')
# Exact Commons short names. Ported, GFDL and custom terms are not accepted.
LICENSES = {
    'CC0': 'https://creativecommons.org/publicdomain/zero/1.0/',
    'Public domain': 'https://creativecommons.org/publicdomain/mark/1.0/',
    **{f'CC BY {v}': f'https://creativecommons.org/licenses/by/{v}/' for v in ('1.0', '2.0', '2.5', '3.0', '4.0')},
    **{f'CC BY-SA {v}': f'https://creativecommons.org/licenses/by-sa/{v}/'
       for v in ('1.0', '2.0', '2.5', '3.0', '4.0')},
}
# Originals come from upload.wikimedia.org, resized copies also from thumb.wikimedia.org.
IMAGE_HOSTS = ('upload.wikimedia.org', 'thumb.wikimedia.org')
# Mirrors image_url() for database ordering.
IMAGE_PATTERN = r'\A(?=.{1,1000}\Z)https://(?:upload|thumb)\.wikimedia\.org/wikipedia/commons/[^\s?#]+\.(?i:jpe?g|png|webp)\Z'
THUMB_WIDTH = 960  # One of the standard Wikimedia thumbnail steps.


def image_url(value):
    """Accept a Commons file or thumbnail URL and drop the tracking query the API adds."""
    if not isinstance(value, str):
        return ''
    try:
        parts = urlsplit(value.strip())
        if parts.scheme != 'https' or parts.netloc not in IMAGE_HOSTS or parts.fragment:
            return ''
        url = urlunsplit(('https', parts.netloc, parts.path, '', ''))
    except ValueError:
        return ''
    return url if re.match(IMAGE_PATTERN, url) else ''


def plain_text(value):
    text = re.sub(r'<(style|script)[^>]*>.*?</\1>', ' ', str(value or ''), flags=re.S | re.I)
    return ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', text)).split())


def first_paragraph(extract):
    for line in str(extract or '').split('\n'):
        # Removed pronunciation templates leave empty brackets behind.
        text = ' '.join(re.sub(r'\(\s*[,;]?\s*\)', '', line).split())
        if text:
            return text if len(text) <= 20000 else ''
    return ''


def photo_fields(info):
    """Return the image fields only when licence, author and file address are all usable."""
    meta = info.get('extmetadata') or {}
    value = lambda name: (meta.get(name) or {}).get('value', '')
    code = plain_text(value('LicenseShortName'))
    credit = plain_text(value('Attribution') or value('Artist'))
    url = image_url(info.get('thumburl') or info.get('url'))
    source = str(info.get('descriptionurl') or '')
    # A truncated author name would be wrong attribution, so long credits are skipped.
    if (code not in LICENSES or not credit or len(credit) > 300 or not url
            or not source.startswith(COMMONS_PAGE) or len(source) > 1000):
        return {}
    return {'image_url': url, 'image_license_code': code, 'image_credit': credit, 'image_source_url': source}


def api_get(url, params, attempts=4):
    # Imported here: content.py loads this module while the catalog itself is still importing.
    from .enrichment import CollectionError, NoRedirect, wd_user_agent

    request = Request(url + '?' + urlencode({**params, 'format': 'json', 'formatversion': '2'}),
                      headers={'User-Agent': wd_user_agent()})
    for attempt in range(1, attempts + 1):
        try:
            with build_opener(NoRedirect()).open(request, timeout=30) as response:
                result = json.load(response)
            if 'error' in result:
                raise CollectionError('Wikimedia rejected the request')
            return result
        except HTTPError as error:
            status, wait = error.code, error.headers.get('Retry-After', '')
            if status != 429 and status < 500:
                break
        except (URLError, OSError, ValueError):
            status, wait = 'network', ''
        if attempt < attempts:
            time.sleep(min(int(wait) if wait.isdigit() else 10 * attempt, 120))
    raise CollectionError(f'Wikimedia request failed ({status})')


def batches(values, size):
    for offset in range(0, len(values), size):
        yield values[offset:offset + size]


def claim_value(entity, prop):
    claims = [c for c in entity.get('claims', {}).get(prop, []) if c.get('rank') != 'deprecated']
    claims.sort(key=lambda c: c.get('rank') != 'preferred')
    return next((c['mainsnak']['datavalue']['value'] for c in claims if 'datavalue' in c['mainsnak']), None)


def collect(qids, checked_at, get=api_get, pause=1, emit=print):
    """{qid: content values} for places with a Korean intro or a usable photo. All-or-nothing."""
    def fetch(url, params):
        result = get(url, params)
        time.sleep(pause)  # One request at a time.
        return result

    titles, files = {}, {}
    for batch in batches(qids, 50):
        entities = fetch('https://www.wikidata.org/w/api.php', {
            'action': 'wbgetentities', 'ids': '|'.join(batch), 'props': 'claims|sitelinks',
            'sitefilter': 'kowiki'})['entities']
        for qid in batch:
            entity = entities.get(qid) or {}
            title = entity.get('sitelinks', {}).get('kowiki', {}).get('title')
            name = claim_value(entity, 'P18')
            if title:
                titles[qid] = title
            if isinstance(name, str) and name:
                files[qid] = name
    emit(f'Wikidata: {len(titles)} Korean articles, {len(files)} photos')

    intros = {}
    for batch in batches(sorted(set(titles.values())), 20):
        query = fetch('https://ko.wikipedia.org/w/api.php', {
            'action': 'query', 'titles': '|'.join(batch), 'prop': 'extracts', 'exintro': 1,
            'explaintext': 1, 'exlimit': 20, 'redirects': 1})['query']
        moved = {row['from']: row['to'] for key in ('normalized', 'redirects') for row in query.get(key, [])}
        pages = {page['title']: page for page in query.get('pages', [])}
        for title in batch:
            target = moved.get(title, title)
            target = moved.get(target, target)
            text = first_paragraph(pages.get(target, {}).get('extract'))
            if text:
                intros[title] = (target, text)
    emit(f'Wikipedia: {len(intros)} intros')

    photos = {}
    for batch in batches(sorted(set(files.values())), 50):
        query = fetch('https://commons.wikimedia.org/w/api.php', {
            'action': 'query', 'titles': '|'.join('File:' + name for name in batch), 'prop': 'imageinfo',
            'iiprop': 'url|extmetadata', 'iiurlwidth': THUMB_WIDTH,
            'iiextmetadatafilter': 'LicenseShortName|Artist|Attribution', 'iiextmetadatalanguage': 'ko'})['query']
        moved = {row['from']: row['to'] for row in query.get('normalized', [])}
        pages = {page['title']: page for page in query.get('pages', [])}
        for name in batch:
            info = pages.get(moved.get('File:' + name, 'File:' + name), {}).get('imageinfo')
            fields = photo_fields(info[0]) if info else {}
            if fields:
                photos[name] = {**fields, 'image_title': name.rsplit('.', 1)[0][:200]}
    emit(f'Commons: {len(photos)} usable photos')

    result = {}
    for qid in qids:
        values = {'description': '', 'description_source_url': '', 'description_checked_at': None,
                  'image_url': '', 'image_title': '', 'image_credit': '', 'image_license_code': '',
                  'image_source_url': '', 'image_checked_at': checked_at}
        if titles.get(qid) in intros:
            title, text = intros[titles[qid]]
            values.update(description=text, description_checked_at=checked_at,
                          description_source_url=WIKIPEDIA_PAGE + quote(title.replace(' ', '_')))
        values.update(photos.get(files.get(qid), {}))
        if len(values['description_source_url']) > 500:
            values.update(description='', description_source_url='', description_checked_at=None)
        if values['description'] or values['image_url']:
            result[qid] = {'provider': PROVIDER, 'source_external_id': qid, **values}
    return result
