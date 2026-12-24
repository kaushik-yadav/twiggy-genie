import math

EARTH_RADIUS_KM = 6371
AVERAGE_SPEED_KMH = 20
MAX_KM_FROM_CENTRE = 25

CITY_CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "madras": "Chennai",
    "new delhi": "Delhi",
    "poona": "Pune",
}


def find_city(text: str) -> str | None:
    """Return the official city name, ignoring case and accepting old names."""
    cleaned = text.strip().lower()
    if cleaned in CITY_ALIASES:
        return CITY_ALIASES[cleaned]
    for city in CITY_CENTRES:
        if city.lower() == cleaned:
            return city
    return None


def distance_km(lat_1: float, lng_1: float, lat_2: float, lng_2: float) -> float:
    """Straight-line distance between two points (haversine formula)."""
    lat_gap = math.radians(lat_2 - lat_1)
    lng_gap = math.radians(lng_2 - lng_1)
    lat_part = math.sin(lat_gap / 2) ** 2
    lng_part = math.sin(lng_gap / 2) ** 2
    scale = math.cos(math.radians(lat_1)) * math.cos(math.radians(lat_2))
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(lat_part + scale * lng_part))


def travel_minutes(kilometres: float) -> int:
    return math.ceil(kilometres / AVERAGE_SPEED_KMH * 60)
