"""Conservative local rules for user-authored preferences; no catalog data leaves the server."""
import re
import unicodedata

from django.db.models import Q

SMALLTALK = {'안녕', '안녕하세요', '안녕하십니까', '반가워', '반가워요', '반갑습니다',
             '감사합니다', '감사해요', '고마워', '고마워요', '고맙습니다',
             'hi', 'hello', 'hey', 'thanks', 'thankyou'}
SECURITY_WORDS = ('북한', '통일', '안보', 'dmz', '분단', '민통선')
SECURITY_NOTE = '안보·통일 관련 관광지'


def is_smalltalk(value):
    text = unicodedata.normalize('NFKC', str(value)).casefold()
    return re.sub(r'[\s.!?~…。！？，,]+', '', text) in SMALLTALK


def security_cancelled(text):
    return bool(re.search(r'(?:북한|통일|안보|dmz|분단|민통선).{0,8}(?:말고|제외|빼|싫|관심\s*없)', text.casefold()))


def security_topic(text):
    return any(word in text.casefold() for word in SECURITY_WORDS) and not security_cancelled(text)


def security_requested(text):
    return security_topic(text) and bool(re.search(r'추천|가고|보고|관련|위주|관심|여행|장소|관광|갈', text))


def local_place_filter(notes):
    if not any(security_topic(note) for note in notes):
        return None
    query = Q()
    for word in SECURITY_WORDS:
        query |= Q(name__icontains=word)
    return query


def has_travel_conditions(conditions):
    return bool(conditions.pace or conditions.walk_less or conditions.places or conditions.notes
                or getattr(conditions, 'early_end_days', None) or getattr(conditions, 'meals', None))


# 일찍 마무리하는 날의 마지막 일정 종료 한도(현지 시각). 화면 안내와 같은 값을 쓴다.
EARLY_END_BY = '15:00'
_EARLY = re.compile(r'일찍|이르게|빨리\s*(?:끝|마무리|마치)')
_EARLY_CANCEL = re.compile(r'일찍[^,.;!?]{0,12}(?:않|말|마세요|취소|빼)|(?:안|못)\s*일찍')
_CLAUSES = re.compile(r'[,.;!?\n]|그리고|하고|하며|이고|이며')


def early_end_days_in(text, duration_days):
    """Days the user asked to finish early / to stop finishing early, read per clause so that
    '1일차는 길게, 3일차는 일찍' only marks day 3. Returns (days_to_add, days_to_remove)."""
    add, drop = set(), set()
    for clause in _CLAUSES.split(text or ''):
        if not _EARLY.search(clause):
            continue
        days = {int(day) for day in re.findall(r'(\d{1,2})\s*일\s*차', clause)}
        if re.search(r'마지막\s*(?:날|일)|막\s*날', clause):
            days.add(duration_days)
        if re.search(r'첫\s*(?:째)?\s*날', clause):
            days.add(1)
        days = {day for day in days if 1 <= day <= duration_days}
        (drop if _EARLY_CANCEL.search(clause) else add).update(days)
    return sorted(add - drop), sorted(drop)
