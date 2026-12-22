"""Fail closed when a free-text condition cannot be grounded in local catalog fields.

This is a conservative vocabulary/name matcher, not a semantic model. Unsupported
qualifiers require clarification instead of silently becoming a regional default.
No catalog text is sent to an external service.
"""
import re
import unicodedata

from django.db.models import Q

from .condition_rules import SECURITY_WORDS


CLARIFY_CONDITIONS = (
    '입력한 조건에 맞는 관광지를 확인할 수 없어 초안을 만들지 않았어요. '
    '조건을 다시 입력해 주세요. 원하는 장소 이름이나 관광지 유형을 구체적으로 적어 주세요.'
)


class UnmatchedConditions(ValueError):
    pass


def names_containing(words):
    query = Q(pk__in=[])
    for word in words:
        query |= Q(name__icontains=word) | Q(name_local__icontains=word)
    return query


# These are candidate-search hints, not verified quality/accessibility claims.
# Subjective preferences such as photography and relaxation use scenic names;
# they never require a literal "사진명소" destination name. More specific names
# are also searched dynamically; this list is not a place list.
SCENIC = names_containing((
    '숲', '산림', '수목원', '식물원', '휴양림', '해변', '해수욕장', '해안',
    '호수', '공원', '폭포', '계곡', '정원', '전망대', '등대', '산책로', '마을',
    '벽화', '거리', '궁궐', '한옥', 'garden', 'park', 'lake', 'beach', 'observatory',
))
MAX_SELECTED_THEMES = 3
MENU_THEMES = {
    '사진·풍경': SCENIC,
    '숲·호수': names_containing(('숲', '산림', '휴양림', '수목원', '호수', '호반', 'forest', 'lake')),
    '바다·해변': names_containing(('바다', '해변', '해수욕장', '해안', 'beach')),
    '문화·전시': Q(category_code='CULTURE'),
    '역사·유적': names_containing(('박물관', '기념관', '유적', '고택', '한옥', '왕릉', '향교', '서원', '궁', '산성', 'museum', 'palace')),
    '산책·공원': names_containing(('산책', '둘레길', '공원', '정원', '수목원', '숲', '해변', 'park', 'trail')),
    '음식점': Q(category_code='FOOD'),
    '카페·디저트': names_containing(('카페', '커피', '베이커리', '디저트', 'cafe', 'café', 'coffee', 'bakery')),
}


def theme_options(places):
    return [{'value': value, 'available': places.filter(query).exists()} for value, query in MENU_THEMES.items()]


# Everyday wording that clearly asks for one menu theme.
THEME_WORDS = (
    ('사진·풍경', r'사진|풍경|경치|경관|야경|포토|인생\s*샷'),
    ('숲·호수', r'숲|호수|수목원|휴양림'),
    ('바다·해변', r'바다|해변|해수욕'),
    ('문화·전시', r'전시|미술관|갤러리|박물관|문화\s*시설'),
    ('역사·유적', r'역사|유적|문화재|문화유산|고궁|궁궐|산성'),
    ('산책·공원', r'산책|둘레길|공원|걷기\s*좋'),
    ('음식점', r'음식점|식당|밥집|맛집|먹거리'),
    ('카페·디저트', r'카페|커피|디저트|베이커리|빵집'),
)
REQUEST_WORDS = r'추천|가고|가\s*보|보고|볼\s*만|찍|구경|즐기|넣어|위주|좋아|원해|싶|알려'
NEGATION_WORDS = r'말고|제외|빼|싫|않|아닌|없'


def themes_in(text):
    """Menu themes named by a positive request; empty for negations and plain chatter."""
    text = unicodedata.normalize('NFKC', str(text)).casefold()
    if re.search(NEGATION_WORDS, text) or not re.search(REQUEST_WORDS, text):
        return []
    return [theme for theme, pattern in THEME_WORDS if re.search(pattern, text)]


def recalls_earlier(text):
    """"Put what I asked above into the conditions" style requests."""
    return bool(re.search(r'위에|위의|아까|앞에|앞서|이전|방금|전에', text)
                and re.search(r'넣어|추가|반영|조건', text))


def grounded_notes(notes, message, places, city_names=(), limit=5, earlier=()):
    """Keep every note the catalog can answer and add themes the message asks for.

    One unreadable note no longer discards the others. Returns (notes, rejected).
    """
    available = {row['value'] for row in theme_options(places) if row['available']}
    kept, rejected = [], False

    def add(note):
        themes = sum(value in MENU_THEMES for value in kept)
        if note in kept or len(kept) >= limit or (note in MENU_THEMES and themes >= MAX_SELECTED_THEMES):
            return
        kept.append(note)

    for note in notes:
        # Every candidate is already inside the trip's cities, so the city name adds nothing.
        for city in city_names:
            short = re.sub(r'(?:특별자치시|특별시|광역시|시|군|구)$', '', city.split()[-1])
            if len(short) >= 2:
                note = re.sub(rf'(?<!\S){re.escape(short)}(?:특별시|광역시|시|군|구)?(?:에서|의|에)?(?!\S)', ' ', note)
        note = ' '.join(note.split())
        if not note:
            continue
        try:
            matching_place_filter([note], places)
        except UnmatchedConditions:
            themes = [theme for theme in named_themes(note) if theme in available]
            for theme in themes:
                add(theme)
            rejected = rejected or not themes
        else:
            add(note)
    # A free note that already says the same thing keeps one chip instead of two.
    covered = {theme for note in kept if note not in MENU_THEMES for theme in named_themes(note)}
    messages = [message, *(earlier if recalls_earlier(message) else ())]
    for theme in (theme for text in messages for theme in themes_in(text)):
        if theme in available and theme not in covered:
            add(theme)
    return kept, rejected


def named_themes(text):
    if re.search(NEGATION_WORDS, text):
        return []
    return [theme for theme, pattern in THEME_WORDS if re.search(pattern, text.casefold())]


def selected_theme_filters(notes):
    return [MENU_THEMES[note] for note in dict.fromkeys(notes) if note in MENU_THEMES]


THEMES = (
    (('자연경관', '자연풍경', '자연', '풍경', '경관', '경치', '뷰', '사진찍기', '사진명소', '사진스팟',
      '사진스폿', '포토스팟', '포토스폿', '포토존', '인생샷', '사진', '힐링', '휴식', '한적한', '조용한', '한적', '조용'), SCENIC),
    (('호수',), names_containing(('호수', '호반', 'lake'))),
    (('숲속', '숲', '산림'), names_containing(('숲', '산림', '휴양림', '수목원', 'forest'))),
    (('바다', '해변', '해수욕장'), names_containing(('바다', '해변', '해수욕장', '해안', 'beach'))),
    (('박물관', '뮤지엄'), names_containing(('박물관', '뮤지엄', 'museum'))),
    (('미술관', '갤러리'), names_containing(('미술관', '갤러리', 'gallery'))),
    (('전망대',), names_containing(('전망대', 'observatory'))),
    (('공원',), names_containing(('공원', 'park'))),
    (('카페',), names_containing(('카페', 'cafe', 'café'))),
    (('커피', '디저트'), names_containing(('카페', '커피', '베이커리', '디저트', 'cafe', 'coffee', 'bakery'))),
    (('산책', '걷기좋은'), names_containing(('산책', '둘레길', '공원', '정원', '수목원', '숲', '해변', 'park', 'trail'))),
    (('야경', '노을', '일몰', '일출'), names_containing(('전망대', '타워', '대교', '해변', '해안', '등대', '스카이', 'tower', 'bridge'))),
    (('역사문화', '문화재', '문화유산', '고궁', '궁궐', '역사', '유적'), names_containing(('박물관', '기념관', '유적', '고택', '한옥', '왕릉', '향교', '서원', '궁', '산성', 'museum', 'palace'))),
    (('실내', '비오는날'), Q(category_code='CULTURE') | names_containing(('아쿠아리움', '수족관', '과학관', '미술관', '박물관'))),
    (('야외',), SCENIC),
    (('데이트', '감성'), SCENIC | names_containing(('카페', '미술관', '갤러리', 'cafe', 'gallery'))),
    (('아이와가기좋은', '아이와함께가기좋은', '키즈', '아이랑놀기좋은'),
     names_containing(('어린이', '공원', '동물원', '수족관', '과학관', '체험', '놀이', '박물관', 'zoo', 'aquarium'))),
    (('문화시설', '문화', '전시'), Q(category_code='CULTURE')),
    (('음식점', '식당', '밥집', '맛집', '먹거리', '음식'), Q(category_code='FOOD')),
    (('레포츠', '레저', '액티비티', '체험'), Q(category_code='LEISURE')),
    (('관광명소',), Q(category_code='ATTRACTION')),
    (SECURITY_WORDS, names_containing(SECURITY_WORDS)),
)

# Only scheduling/party preferences whose meaning does not assert a catalog
# property may pass without a destination filter. Unknown remaining words fail.
LOGISTICS = (
    r'(?:남은\s*)?(?:일정|출발|시작)(?:을|를)?\s*(?:늦춰|당겨|미뤄|앞당겨)\s*(?:주세요|줘|요)?',
    r'(?:많이\s*)?(?:걷는\s*거리|걷는\s*정도|걷기|도보|이동\s*거리|이동\s*부담)(?:를|은|는|가)?\s*(?:줄여(?:줘|요)?|줄이기|줄이고|짧게|적게|최소화)',
    r'(?:여유로운|여유롭게|천천히|느긋하게|알찬|빡빡한|균형\s*잡힌)\s*(?:일정|여행)?',
    r'(?:부모님|여자친구|남자친구|친구|가족|아이|연인|혼자)(?:과|와|랑|이랑)?\s*(?:함께하는|함께|둘이)?\s*(?:여행)?',
    r'(?:[1-9][0-9]?일차|오전|오후|아침|점심|저녁|밤|낮)(?:에는|부터|까지|은|는|에)?',
)
FILLER = (
    '추천해 주세요', '추천해주세요', '추천해줘', '추천해 줘', '가고 싶어요', '가고 싶어',
    '보고 싶어요', '보고 싶어', '가고싶어요', '가고싶어', '보고싶어요', '보고싶어',
    '하고 싶어요', '하고 싶어', '하고싶어요', '하고싶어', '하고 싶은', '가고 싶은', '가고싶은',
    '관련된', '관련', '위주로', '위주', '중심으로', '우선', '선호', '좋은', '예쁜', '이쁜',
    '가볼 만한', '가볼만한', '가기 좋은', '가기좋은', '찍기 좋은', '찍기좋은', '명소', '스팟', '스폿',
    '해 주세요', '해주세요', '해줘', '맛있는', '장소', '관광지', '추천', '일정', '여행', '구경', '방문', '함께', '투어',
)


def matching_place_filter(notes, places):
    """Every condition is an alternative (OR); the result marks wanted places, it does not require them all.

    Return None for logistics-only conditions. Any unrecognized word or empty
    match raises; another valid note/pace/required place cannot mask that failure.
    """
    chosen = list(dict.fromkeys(note for note in notes if note in MENU_THEMES))
    if len(chosen) > MAX_SELECTED_THEMES:
        raise UnmatchedConditions()
    menu_query = None
    for value in chosen:
        query = MENU_THEMES[value]
        if not places.filter(query).exists():
            raise UnmatchedConditions()
        menu_query = query if menu_query is None else menu_query | query
    combined = None
    for note in notes:
        if note in MENU_THEMES:
            continue
        text = unicodedata.normalize('NFKC', note).casefold()
        # Spaces in ordinary compound preferences must not change acceptance.
        for expression, replacement in (
            (r'사진(?:이|을)?\s*(?:잘\s*나오는|잘\s*찍히는|찍을\s*수\s*있는)', '사진명소'),
            (r'사진\s*(?:찍기|촬영하기|촬영)', '사진찍기'),
            (r'사진\s*(?:명소|스팟|스폿)', '사진명소'),
            (r'포토\s*(?:존|스팟|스폿)', '포토존'),
            (r'인생\s*샷', '인생샷'),
            (r'비\s*오는\s*날', '비오는날'),
            (r'걷기\s*좋은', '걷기좋은'),
            (r'산책하기\s*좋은', '산책'),
            (r'(?:사람(?:이)?\s*적은|사람(?:이)?\s*많지\s*않은|붐비지\s*않는)', '한적한'),
            (r'아이(?:와|랑)\s*(?:함께\s*)?(?:가기|놀기)\s*좋은', '키즈'),
        ):
            text = re.sub(expression, replacement, text)
        # Do not mistake a negated/quantified property for positive evidence.
        # These need clarification until their semantics are explicitly supported.
        if re.search(r'말고|제외|빼|싫|않|아닌|없|무료|저렴|비싼|혼잡|운영|영업|휠체어|계단', text):
            raise UnmatchedConditions()
        # An exact catalog name takes priority over splitting a compound name
        # into a broad theme (e.g. "고성문화원" must not become any cultural site).
        named = text
        for phrase in sorted(FILLER, key=len, reverse=True):
            named = named.replace(phrase, ' ')
        named = named.strip(' .!?~')
        if len(named) >= 2 and places.filter(Q(name__iexact=named) | Q(name_local__iexact=named)).exists():
            query = Q(name__iexact=named) | Q(name_local__iexact=named)
            combined = query if combined is None else combined | query
            continue
        understood = False
        for expression in LOGISTICS:
            text, count = re.subn(expression, ' ', text)
            understood = understood or bool(count)
        text = re.sub(r'사진\s*찍기', '사진찍기', text)
        alternatives = None
        broad_preference = None
        for index, (words, query) in enumerate(THEMES):
            pattern = '|'.join(re.escape(word) for word in sorted(words, key=len, reverse=True))
            text, count = re.subn(pattern, ' ', text)
            if count:
                understood = True
                if index == 0 or '데이트' in words:
                    broad_preference = query if broad_preference is None else broad_preference | query
                else:
                    alternatives = query if alternatives is None else alternatives | query
        if alternatives is None:
            alternatives = broad_preference
        for phrase in sorted(FILLER, key=len, reverse=True):
            text = text.replace(phrase, ' ')
        tokens = re.findall(r'[^\W_]+', text)
        specific = None
        for token in tokens:
            if token in ('과', '와', '및', '또는', '혹은', '나', '이나', '그리고', '중', '같은', '같이', '곳', '곳들'):
                continue
            token = re.sub(r'(?:으로|에서|까지|이랑|하고|이나|거나|처럼|관련|과|와|을|를|은|는|이|가|에|로)$', '', token)
            if not token:
                continue
            if len(token) < 2:
                raise UnmatchedConditions()
            query = names_containing((token,))
            if not places.filter(query).exists():
                raise UnmatchedConditions()
            understood = True
            specific = query if specific is None else specific & query
        if not understood:
            raise UnmatchedConditions()
        query = alternatives
        if specific is not None:
            query = specific if query is None else query & specific
        if query is not None:
            combined = query if combined is None else combined | query
    if menu_query is not None:
        combined = menu_query if combined is None else combined | menu_query
    if combined is not None and not places.filter(combined).exists():
        raise UnmatchedConditions()
    return combined
