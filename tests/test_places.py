import httpx2
import pytest

from backend.api import places as routes
from backend.services import places

KORAMANGALA = {
    "properties": {
        "countrycode": "IN",
        "name": "Koramangala",
        "district": "Sri Lakshmi Devi Ward",
        "state": "Karnataka",
        "postcode": "560034",
    },
    "geometry": {"coordinates": [77.6245, 12.9352]},
}
JAIPUR = {
    "properties": {"countrycode": "IN", "name": "Jaipur", "state": "Rajasthan"},
    "geometry": {"coordinates": [75.7873, 26.9124]},
}
BUS_STOP = {
    "properties": {**KORAMANGALA["properties"], "osm_value": "bus_stop", "name": "A stop"},
    "geometry": KORAMANGALA["geometry"],
}
PARIS = {
    "properties": {"countrycode": "FR", "name": "Paris", "state": "Ile-de-France"},
    "geometry": {"coordinates": [2.35, 48.85]},
}


@pytest.fixture
def map_answers(monkeypatch):
    """Replace the map, and record what it was asked."""
    asked = []

    def ask_map(path, parameters):
        asked.append((path, parameters))
        return [JAIPUR, PARIS, BUS_STOP, KORAMANGALA, KORAMANGALA]

    monkeypatch.setattr(places, "ask_map", ask_map)
    places.search_places.cache_clear()
    places.name_place.cache_clear()
    yield asked
    places.search_places.cache_clear()
    places.name_place.cache_clear()


def test_addresses_are_suggested_without_a_login(new_client, map_answers):
    response = new_client().post("/api/places/search", json={"text": "  Koramangala "})
    assert response.json() == [
        {
            "title": "Koramangala",
            "detail": "Sri Lakshmi Devi Ward, Karnataka 560034",
            "city": "Bengaluru",
            "lat": 12.9352,
            "lng": 77.6245,
        },
        {
            "title": "Jaipur",
            "detail": "Rajasthan",
            "city": None,
            "lat": 26.9124,
            "lng": 75.7873,
        },
    ]


def test_the_same_search_asks_the_map_once(new_client, map_answers):
    client = new_client()
    for text in ("koramangala", "Koramangala", " KORAMANGALA"):
        client.post("/api/places/search", json={"text": text})
    assert len(map_answers) == 1


@pytest.mark.parametrize("text", ["     ", "a    ", " ab "])
def test_spaces_do_not_count_as_a_search(new_client, map_answers, text):
    response = new_client().post("/api/places/search", json={"text": text})
    assert response.status_code == 422 or response.json() == []
    assert map_answers == []


def test_a_shared_location_becomes_an_address(new_client, map_answers):
    response = new_client().post("/api/places/here", json={"lat": 12.93521234, "lng": 77.6245})
    assert response.json()[0]["city"] == "Bengaluru"
    assert map_answers[0][1]["lat"] == 12.9352


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("search", {"text": "ab"}),
        ("search", {"text": "x" * 101}),
        ("search", {"text": "pune", "url": "http://example.com"}),
        ("here", {"lat": 91, "lng": 0}),
        ("here", {"lat": "NaN", "lng": 0}),
    ],
)
def test_wrong_place_searches_are_refused(new_client, map_answers, path, body):
    assert new_client().post(f"/api/places/{path}", json=body).status_code == 422
    assert map_answers == []


def test_place_searches_are_limited(new_client, map_answers, monkeypatch):
    monkeypatch.setattr(routes, "SEARCHES_PER_DAY", 0)
    response = new_client().post("/api/places/search", json={"text": "koramangala"})
    assert response.status_code == 429
    assert map_answers == []


def test_a_map_that_does_not_answer_gives_a_clear_error(new_client, monkeypatch):
    def fail(*_, **__):
        raise httpx2.ConnectError("secret detail")

    monkeypatch.setattr(httpx2, "get", fail)
    places.search_places.cache_clear()
    response = new_client().post("/api/places/search", json={"text": "somewhere"})
    assert response.status_code == 503
    assert "Type your address" in response.json()["error"]["message"]
    assert "secret" not in response.text


def test_a_picked_address_gives_the_real_distance(sign_up):
    """Without a spot on the map, every address in a city would be equally far away."""
    client = sign_up(city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    from_centre = client.get("/api/cart").json()
    address = {"line": "Koramangala", "city": "Bengaluru", "lat": 13.0422, "lng": 77.6135}
    client.patch("/api/me", json={"address": address})
    from_next_door = client.get("/api/cart").json()
    assert from_next_door["distance_km"] == 0.0
    assert from_centre["distance_km"] > 5
    assert from_next_door["eta_minutes"] < from_centre["eta_minutes"]
