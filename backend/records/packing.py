"""Season-aware packing basics and duplicate detection for the checklist. No external requests."""
from .models import ChecklistItem

# Items that mean the same thing share one group, so '신분증' and '여권 대신 신분증' are not both suggested.
SIMILAR_GROUPS = (
    ("laptop-charger", ("노트북",)),
    ("id", ("신분증", "주민등록증", "운전면허증")),
    ("passport", ("여권",)),
    ("clothes", ("갈아입", "갈아 입", "여벌", "여분의 옷", "여분 옷")),
    ("phone-charger", ("충전기", "충전 케이블")),
    ("sunscreen", ("선크림", "썬크림", "자외선 차단", "선블록", "선스크린")),
    ("toiletries", ("세면도구", "세면 도구")),
    ("umbrella", ("우산",)),
    ("bottle", ("물병", "텀블러", "물통")),
    ("adapter", ("어댑터", "변환 플러그", "돼지코")),
    ("payment", ("결제 수단",)),
    ("walking-shoes", ("편한 신발", "운동화")),
    ("outerwear", ("외투", "겉옷")),
)
# A label such as '장갑·목도리' names two things; it repeats another one only when both are already covered.
COMBINABLE = (
    ("gloves", ("장갑",)),
    ("muffler", ("목도리",)),
    ("lip-balm", ("립밤",)),
    ("moisturizer", ("보습",)),
)
SOUTHERN = {"AU", "NZ"}
TROPICAL = {"SG", "VN", "TH", "PH", "ID", "MY"}
SEASON_NAMES = {"WINTER": "겨울", "SPRING": "봄", "SUMMER": "여름", "AUTUMN": "가을", "RAINY": "장마철", "TROPICAL": "덥고 습한 지역"}
SEASON_ITEMS = {
    "WINTER": ["핫팩", "두꺼운 외투", "장갑·목도리", "립밤·보습제"],
    "SPRING": ["얇은 겉옷"],
    "SUMMER": ["선크림", "모자", "휴대용 선풍기"],
    "AUTUMN": ["얇은 겉옷"],
    "RAINY": ["우산", "우비", "젖은 옷을 넣을 비닐봉지"],
    "TROPICAL": ["선크림", "모기 기피제", "우산"],
}
WATER_ITEMS = ["수영복", "방수 가방"]


def similar_keys(label):
    """Keys of what the label covers. A label is a duplicate when all of its keys are already taken."""
    text = " ".join(label.split()).casefold()
    for name, words in SIMILAR_GROUPS:
        if any(word in text for word in words):
            return {name}
    parts = {name for name, words in COMBINABLE if any(word in text for word in words)}
    return parts or {ChecklistItem.key(label)}


def season_for(month, country_code):
    """Season of the destination in the departure month; None when the month is unknown."""
    if month is None:
        return None
    if country_code in TROPICAL:
        return "TROPICAL"
    if country_code in SOUTHERN:
        month = (month + 5) % 12 + 1
    if month in (12, 1, 2):
        return "WINTER"
    if month in (3, 4, 5):
        return "SPRING"
    if month in (6, 7) and country_code == "KR":
        return "RAINY"
    if month in (6, 7, 8):
        return "SUMMER"
    return "AUTUMN"


def activity_labels(activities, season):
    """(labels, notes). Swimming gear is not suggested in winter outside the tropics; the user is told why."""
    labels, notes = [], []
    for activity in activities:
        if activity == "WATER":
            if season == "WINTER":
                notes.append("겨울 출발이라 물놀이 준비물(수영복 등)은 제외했어요. 온천·실내 수영장을 이용하면 직접 추가해 주세요.")
            else:
                labels.extend(WATER_ITEMS)
        else:
            labels.extend({"WALK": ["걷기 편한 신발"], "OUTDOOR": ["바람막이", "물병"], "WORK": ["노트북 충전기"]}[activity])
    return labels, notes
