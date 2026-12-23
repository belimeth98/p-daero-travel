"""Small geographic helpers shared by apps."""
from math import asin, cos, radians, sin, sqrt


def distance_km(a, b):
    """Great-circle distance between two (latitude, longitude) pairs in kilometres."""
    (lat1, lon1), (lat2, lon2) = a, b
    d_lat, d_lon = radians(lat2 - lat1), radians(lon2 - lon1)
    h = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))
