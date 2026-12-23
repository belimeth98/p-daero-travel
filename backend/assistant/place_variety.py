"""Conservative local planning tags, not verified provider categories."""
import re

LABELS = {'CAFE': '카페', 'FOOD': '음식점', 'MUSEUM': '박물관', 'GALLERY': '미술관',
          'VIEWPOINT': '전망대', 'BEACH': '해변', 'FOREST': '숲·수목원', 'PARK': '공원',
          'HISTORY': '역사·유적', 'ACTIVITY': '체험·놀이', 'CULTURE': '문화시설'}
RULES = (
    ('CAFE', r'카페|커피|café|\bcafe\b|\bcoffee\b'),
    ('FOOD', r'식당|음식점|맛집|횟집|레스토랑|\brestaurant\b'),
    ('MUSEUM', r'박물관|\bmuseum\b'), ('GALLERY', r'미술관|갤러리|\bgallery\b'),
    ('VIEWPOINT', r'전망대|전망탑|스카이워크|\blookout\b|\bviewpoint\b|\bobservatory\b'),
    ('BEACH', r'해변|해수욕장|비치|해운대|광안리|\bbeach\b'),
    ('FOREST', r'수목원|휴양림|숲|\bforest\b|\bbotanic(?:al)?\b'),
    ('ACTIVITY', r'테마파크|놀이공원|워터파크|\bamusement\b'),
    ('PARK', r'공원|\bpark\b'),
    ('HISTORY', r'궁궐|유적|고궁|사찰|\bpalace\b|\btemple\b|\bruins\b'),
)


def place_kind(name, category=''):
    text = str(name or '').casefold()
    if re.search(r'호텔|숙소|\bhotel\b|\bhostel\b', text):
        return ''
    for kind, pattern in RULES:
        if re.search(pattern, text):
            return kind
    return {'FOOD': 'FOOD', 'CULTURE': 'CULTURE'}.get(category, '')


def repeated_type_preference(content, previous=False):
    text = re.sub(r'\s+', '', content).casefold()
    if re.search(r'골고루|다양하게|섞어|섞어서|만(?:은)?말고|위주(?:로)?말고|만.*(?:싫|않|취소)', text):
        return False
    if re.search(r'(?:해변|바다|비치|박물관|미술관|카페|공원|숲)(?:만|위주)', text):
        return True
    return previous
