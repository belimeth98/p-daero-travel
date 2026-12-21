"""Use full domestic administrative labels without changing city identities."""
from .standards import CITIES


STANDARD_CITY_NAMES = {"kr-" + values[0]: prefix for prefix, values in CITIES.items()}


def canonical_city_name(country_code, city_key, name, admin_area=""):
    if country_code != "KR":
        return name
    if city_key in STANDARD_CITY_NAMES:
        return STANDARD_CITY_NAMES[city_key]
    name = " ".join(str(name or "").split())
    area = " ".join(str(admin_area or "").split())
    if area and name and name != area and not name.startswith(area + " "):
        # Only combine an explicitly supplied municipality and province.
        # Do not invent missing administrative divisions from a place name.
        if " " not in name and name.endswith(("시", "군")):
            return area + " " + name
    return name
