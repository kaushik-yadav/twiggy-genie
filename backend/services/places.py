import re
from dataclasses import dataclass
from functools import lru_cache

import httpx2

from backend.errors import TwiggyError
from backend.geo import CITY_CENTRES, MAX_KM_FROM_CENTRE, distance_km

# A free search of OpenStreetMap by Komoot. It is asked rarely and answers are kept in memory.
PLACES_URL = "https://photon.komoot.io"
TIMEOUT_SECONDS = 5
MOST_PLACES = 6
# Points on the map that nobody lives at.
NOT_AN_ADDRESS = {
    "bus_stop",
    "stop",
    "platform",
    "subway_entrance",
    "atm",
    "map",
    "courthouse",
    "wastewater_plant",
    "water_works",
    "substation",
}


@dataclass(frozen=True)
class Place:
    """A spot on the map. The city is None where Twiggy does not deliver."""

    title: str
    detail: str
    city: str | None
    lat: float
    lng: float


def find_delivery_city(lat: float, lng: float) -> str | None:
    """The nearest of our cities, when the spot is close enough to it."""
    distances = {city: distance_km(lat, lng, *centre) for city, centre in CITY_CENTRES.items()}
    nearest = min(distances, key=distances.get)
    return nearest if distances[nearest] <= MAX_KM_FROM_CENTRE else None


def ask_map(path: str, parameters: dict) -> list[dict]:
    try:
        response = httpx2.get(
            f"{PLACES_URL}/{path}", params={"lang": "en", **parameters}, timeout=TIMEOUT_SECONDS
        )
        response.raise_for_status()
        return response.json()["features"]
    except (httpx2.HTTPError, KeyError, ValueError) as error:
        message = "Address search is not available right now. Type your address and pick a city."
        raise TwiggyError("PLACES_UNAVAILABLE", message, 503) from error


def list_parts(facts: dict, names: tuple[str, ...]) -> list[str]:
    """The named facts without repeats, from the smallest area to the largest."""
    parts = []
    for name in names:
        part = str(facts.get(name) or "").strip()
        if part and part not in parts:
            parts.append(part)
    return parts


def read_place(feature: dict) -> Place | None:
    facts = feature.get("properties", {})
    if facts.get("countrycode") != "IN" or facts.get("osm_value") in NOT_AN_ADDRESS:
        return None
    lng, lat = feature["geometry"]["coordinates"]
    street = " ".join(list_parts(facts, ("housenumber", "street")))
    parts = list_parts(
        {**facts, "street": street}, ("name", "street", "locality", "district", "city", "state")
    )
    pincode = str(facts.get("postcode") or "")
    if len(parts) < 2:
        return None
    detail = ", ".join(parts[1:4])
    if re.fullmatch(r"\d{6}", pincode) and pincode not in parts:
        detail += f" {pincode}"
    return Place(parts[0], detail, find_delivery_city(lat, lng), lat, lng)


def read_places(features: list[dict]) -> tuple[Place, ...]:
    """Each address once, the ones we deliver to first."""
    places = {}
    for feature in features:
        place = read_place(feature)
        if place:
            places.setdefault((place.title, place.detail), place)
    ordered = sorted(places.values(), key=lambda place: place.city is None)
    return tuple(ordered[:MOST_PLACES])


@lru_cache(maxsize=2000)
def search_places(text: str) -> tuple[Place, ...]:
    """Areas, streets, buildings and PIN codes all over India."""
    return read_places(ask_map("api/", {"q": text, "limit": 20, "countrycode": "IN"}))


@lru_cache(maxsize=2000)
def name_place(lat: float, lng: float) -> tuple[Place, ...]:
    return read_places(ask_map("reverse", {"lat": lat, "lon": lng, "limit": 5}))
