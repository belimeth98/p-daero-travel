"""Server-side hints that make a draft usable: how close places are, how long a visit takes, how many
places a day should hold. Coordinates stay on the server; the model only receives opaque area numbers.
This module performs no external requests and no database writes."""
from collections import defaultdict
from datetime import time
from math import asin, cos, radians, sin, sqrt

AREA_RADIUS_KM = 6          # places closer than this share an `area` number
FAR_APART_KM = 15           # two new places on one day farther apart than this get a warning
FAR_APART_WALKING_KM = 8    # ... stricter when the user asked to walk less
EARLY_END_TIME = time(15, 0)
# 방문에 보통 걸리는 시간(분). 확인된 운영 시간이 아니라 일정을 짜기 위한 기본값이다.
VISIT_MINUTES = {"ATTRACTION": 90, "CULTURE": 90, "LEISURE": 120, "FOOD": 60}
DEFAULT_VISIT_MINUTES = 60
# 하루에 담을 장소 수의 목표. 상한(max_additions_per_day)과 달리 "이만큼은 채우기"를 뜻한다.
TARGET_PER_DAY = {"RELAXED": 3, "BALANCED": 4, "ACTIVE": 6}
MAX_CHANGES = 12


def distance_km(a, b):
    """Great-circle distance between two (latitude, longitude) pairs in kilometres."""
    (lat1, lon1), (lat2, lon2) = a, b
    d_lat, d_lon = radians(lat2 - lat1), radians(lon2 - lon1)
    h = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def coordinates(place):
    if place.latitude is None or place.longitude is None:
        return None
    return float(place.latitude), float(place.longitude)


def area_numbers(places):
    """{place.pk: area} grouping nearby places, in order of first appearance. Places without coordinates are omitted."""
    seeds, result = [], {}
    for place in places:
        point = coordinates(place)
        if point is None:
            continue
        for number, seed in enumerate(seeds, 1):
            if distance_km(seed, point) <= AREA_RADIUS_KM:
                result[place.pk] = number
                break
        else:
            seeds.append(point)
            result[place.pk] = len(seeds)
    return result


def target_per_day(pace, planned_days):
    """How many new places per day to aim for; a draft carries at most MAX_CHANGES changes in total."""
    return max(1, min(TARGET_PER_DAY[pace], MAX_CHANGES // max(1, planned_days)))


def far_apart_days(added, walking_less):
    """Days on which new places are farther apart than a comfortable day trip. `added` is [(day, place), ...]."""
    limit = FAR_APART_WALKING_KM if walking_less else FAR_APART_KM
    by_day = defaultdict(list)
    for day, place in added:
        point = coordinates(place)
        if point is not None:
            by_day[day].append(point)
    return sorted(day for day, points in by_day.items()
                  if any(distance_km(a, b) > limit for i, a in enumerate(points) for b in points[i + 1:]))
