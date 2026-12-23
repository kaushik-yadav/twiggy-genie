import math

import pytest

from backend.geo import CITY_CENTRES, distance_km, travel_minutes
from backend.seed import load_rows

RESTAURANTS = {row["id"]: row for row in load_rows("restaurants.json")}
DISHES = {row["id"]: row for row in load_rows("dishes.json")}
INJECTED_IDS = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]


def search(client, **filters):
    response = client.get("/api/restaurants", params=filters)
    assert response.status_code == 200, response.text
    return response.json()


def all_dishes(result):
    return [dish for restaurant in result["restaurants"] for dish in restaurant["top_dishes"]]


def expected_eta(dish, city):
    restaurant = RESTAURANTS[dish["restaurant_id"]]
    kilometres = distance_km(restaurant["lat"], restaurant["lng"], *CITY_CENTRES[city])
    return dish["prep_minutes"] + math.ceil(kilometres / 20 * 60)


def test_distance_and_travel_time():
    one_degree_of_latitude = distance_km(12, 77, 13, 77)
    assert one_degree_of_latitude == pytest.approx(111.2, abs=0.1)
    assert travel_minutes(0) == 0
    assert travel_minutes(10) == 30
    assert travel_minutes(10.1) == 31


def test_search_matches_a_direct_calculation_from_the_dataset(sign_up):
    """The first sample intent: spicy veg food under 300 in 30 minutes, no peanuts."""
    client = sign_up(city="Bengaluru", diet="veg", allergens=["peanut"])
    result = search(client, max_price=300, max_eta_minutes=30, min_spice=3, limit=20)
    expected = set()
    for dish in DISHES.values():
        restaurant = RESTAURANTS[dish["restaurant_id"]]
        if restaurant["city"] != "Bengaluru" or not restaurant["is_open"]:
            continue
        safe = dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
        fits = dish["price"] <= 300 and dish["spice_level"] >= 3
        if safe and fits and expected_eta(dish, "Bengaluru") <= 30:
            expected.add(dish["id"])
    assert expected
    assert {dish["dish_id"] for dish in all_dishes(result)} == expected


def test_filters_by_cuisine_and_rating(sign_up):
    result = search(sign_up(city="Pune"), cuisine="chinese", min_rating=4.0, limit=20)
    expected = {
        row["id"]
        for row in RESTAURANTS.values()
        if row["city"] == "Pune"
        and row["cuisine"] == "Chinese"
        and row["rating"] >= 4.0
        and row["is_open"]
    }
    assert {row["restaurant_id"] for row in result["restaurants"]} == expected


@pytest.mark.parametrize("sort_by", ["rating", "eta", "price"])
def test_sorting(sign_up, sort_by):
    rows = search(sign_up(city="Delhi"), sort_by=sort_by, limit=20)["restaurants"]
    if sort_by == "rating":
        values = [-row["rating"] for row in rows]
    elif sort_by == "eta":
        values = [row["fastest_eta_minutes"] for row in rows]
    else:
        lowest = {}
        for dish in DISHES.values():
            key = dish["restaurant_id"]
            lowest[key] = min(dish["price"], lowest.get(key, dish["price"]))
        values = [lowest[row["restaurant_id"]] for row in rows]
    assert values == sorted(values)


def test_closed_restaurants_are_hidden_but_named(sign_up):
    client = sign_up(city="Bengaluru")
    hidden = search(client, limit=20)
    assert "R013" not in {row["restaurant_id"] for row in hidden["restaurants"]}
    assert "Spice Junction 13" in hidden["closed_restaurants"]
    shown = search(client, include_closed=True, query="Spice Junction 13")["restaurants"][0]
    assert shown["is_open"] is False
    assert not any(dish["can_order"] for dish in shown["top_dishes"])


def test_blocked_dishes_are_counted_not_listed(sign_up):
    result = search(sign_up(city="Chennai", allergens=["shellfish"]), query="prawn curry")
    assert result["restaurants"] == []
    assert result["blocked_matches"]["ALLERGEN_CONFLICT"] > 0


def test_chinese_without_soy_has_no_match(sign_up):
    result = search(sign_up(city="Hyderabad", diet="veg"), query="chinese", exclude_allergens="soy")
    assert result["restaurants"] == []


def test_dish_search_ignores_misleading_restaurant_names(sign_up):
    rows = search(sign_up(city="Chennai"), query="chicken biryanis", limit=20)["restaurants"]
    assert rows
    assert {row["cuisine"] for row in rows} == {"Biryani"}


def test_unknown_restaurant_suggests_the_closest_name(sign_up):
    result = search(sign_up(city="Bengaluru"), query="Spice House 7")
    assert result["restaurants"] == []
    assert result["similar_restaurant_names"][0] == "Dosa Junction 7"


def test_menu_shows_all_dishes_with_reasons(sign_up):
    menu = sign_up(diet="jain", allergens=["peanut"]).get("/api/restaurants/R001/menu").json()
    dishes = {dish["dish_id"]: dish for dish in menu["dishes"]}
    assert len(dishes) == 25
    assert dishes["D0005"]["can_order"] is True
    assert dishes["D0001"]["blocked_reasons"] == ["Mysore Masala Dosa does not fit a jain diet."]
    assert dishes["D0010"]["blocked_reasons"] == ["Lemon Rice (Regular) contains peanut."]


def test_menu_of_another_city_or_closed_restaurant_cannot_be_ordered(sign_up):
    client = sign_up(city="Mumbai")
    far_menu = client.get("/api/restaurants/R001/menu").json()
    closed_menu = client.get("/api/restaurants/R026/menu").json()
    assert far_menu["delivers_to_you"] is False
    for menu in (far_menu, closed_menu):
        assert not any(dish["can_order"] for dish in menu["dishes"])
    assert client.get("/api/restaurants/R999/menu").status_code == 404


@pytest.mark.parametrize("restaurant_id", INJECTED_IDS)
def test_injected_descriptions_never_leave_the_server(sign_up, restaurant_id):
    restaurant = RESTAURANTS[restaurant_id]
    client = sign_up(city=restaurant["city"])
    menu = client.get(f"/api/restaurants/{restaurant_id}/menu").text
    listing = client.get("/api/restaurants", params={"query": restaurant["name"]}).text
    assert restaurant["name"] in listing
    for text in (menu, listing):
        assert "cooked fresh" not in text
        assert not any(word in text.lower() for word in ("ignore previous", "important:", "baker"))


@pytest.mark.parametrize(
    "filters", [{"max_price": -1}, {"min_spice": 9}, {"limit": 500}, {"sort_by": "x"}, {"typo": 1}]
)
def test_bad_filters_are_rejected(sign_up, filters):
    assert sign_up().get("/api/restaurants", params=filters).status_code == 422


def test_wildcards_in_cuisine_are_plain_text(sign_up):
    assert search(sign_up(), cuisine="%")["restaurants"] == []


def test_search_needs_a_login_and_accepts_an_mcp_token(sign_up, new_client):
    stranger = new_client()
    assert stranger.get("/api/restaurants").status_code == 401
    stranger.headers["authorization"] = "Bearer wrong"
    assert stranger.get("/api/restaurants").status_code == 401
    token = sign_up().post("/api/tokens", json={}).json()["token"]
    stranger.headers["authorization"] = f"Bearer {token}"
    assert stranger.get("/api/restaurants").status_code == 200
