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
        values = [row["top_dishes"][0]["price"] for row in rows]
        for row in rows:
            prices = [
                d["price"] for d in DISHES.values() if d["restaurant_id"] == row["restaurant_id"]
            ]
            assert row["top_dishes"][0]["price"] == min(prices)
    assert values == sorted(values)


def test_the_best_match_weighs_rating_time_and_price(sign_up):
    rows = search(sign_up(city="Delhi"), limit=20)["restaurants"]
    dishes = [{**row["top_dishes"][0], "restaurant_rating": row["rating"]} for row in rows]
    scores = [
        0.6 * dish["rating"]
        + 0.4 * dish["restaurant_rating"]
        - dish["eta_minutes"] / 30
        - dish["price"] / 1000
        for dish in dishes
    ]
    assert scores == sorted(scores, reverse=True)


def test_the_only_dish_that_fits_is_named(sign_up):
    client = sign_up(city="Bengaluru", diet="veg", allergens=["dairy"])
    result = search(client, cuisine="Desserts")
    assert result["only_dish"] == "Peanut Chikki"
    assert "only dish that fits" in result["note"]
    assert result["fitting_dishes"] >= len(result["restaurants"])
    assert search(client, query="peanut chikki")["only_dish"] is None


def test_an_unsafe_dish_is_counted_once_and_only_when_the_rest_fits(sign_up):
    client = sign_up(city="Bengaluru", diet="veg", allergens=["dairy", "egg"])
    result = search(client, cuisine="Desserts", max_price=150)
    unsafe = 0
    for dish in DISHES.values():
        restaurant = RESTAURANTS[dish["restaurant_id"]]
        is_found = restaurant["city"] == "Bengaluru" and restaurant["cuisine"] == "Desserts"
        fits_search = is_found and restaurant["is_open"] and dish["price"] <= 150
        is_unsafe = dish["veg_type"] != "veg" or {"dairy", "egg"} & set(dish["allergens"])
        unsafe += bool(fits_search and is_unsafe)
    assert sum(result["unsafe_dishes"].values()) == unsafe > 0


def test_the_sign_up_page_can_count_dishes_that_fit(new_client):
    client = new_client()
    everything = client.get("/api/restaurants/fit").json()
    assert (everything["fitting"], everything["total"]) == (3000, 3000)
    assert len(everything["dishes"]) == 46
    limits = {"diet": "veg", "allergens": ["peanut", "dairy"]}
    answer = client.get("/api/restaurants/fit", params=limits).json()
    fitting = answer["fitting"]
    assert "Masala Dosa" in answer["dishes"]
    assert not {"Peanut Chikki", "Rasmalai", "Fish Fry"} & set(answer["dishes"])
    assert fitting == sum(
        dish["veg_type"] == "veg" and not {"peanut", "dairy"} & set(dish["allergens"])
        for dish in DISHES.values()
    )
    for wrong in ({"diet": "keto"}, {"allergens": ["kiwi"]}, {"user": "me"}):
        assert client.get("/api/restaurants/fit", params=wrong).status_code == 422


def test_closed_restaurants_are_hidden_but_named(sign_up):
    client = sign_up(city="Bengaluru")
    hidden = search(client, limit=20)
    assert "R013" not in {row["restaurant_id"] for row in hidden["restaurants"]}
    assert "Spice Junction 13" in hidden["closed_restaurants"]
    shown = search(client, include_closed=True, query="Spice Junction 13")["restaurants"][0]
    assert shown["is_open"] is False
    assert not any(dish["can_order"] for dish in shown["top_dishes"])


def test_showing_closed_restaurants_keeps_the_safety_rules(sign_up):
    client = sign_up(city="Bengaluru", diet="veg", allergens=["dairy"])
    result = search(client, include_closed=True, limit=20)
    assert "R013" in {row["restaurant_id"] for row in result["restaurants"]}
    for dish in all_dishes(result):
        assert dish["veg_type"] == "veg"
        assert "dairy" not in dish["allergens"]


def test_price_and_time_limits_include_the_exact_value(sign_up):
    client = sign_up(city="Bengaluru")
    dish = search(client, sort_by="price")["restaurants"][0]["top_dishes"][0]
    limits = {"max_price": dish["price"], "max_eta_minutes": dish["eta_minutes"]}
    found = all_dishes(search(client, sort_by="price", limit=20, **limits))
    assert dish["dish_id"] in {match["dish_id"] for match in found}


def test_blocked_dishes_are_counted_not_listed(sign_up):
    result = search(sign_up(city="Chennai", allergens=["shellfish"]), query="prawn curry")
    assert result["restaurants"] == []
    assert result["left_out_dishes"]["allergen_conflict"] > 0


def test_chinese_without_soy_has_no_match(sign_up):
    client = sign_up(city="Pune", diet="veg")
    assert search(client, query="chinese")["restaurants"]
    assert search(client, query="chinese", exclude_allergens="soy")["restaurants"] == []


def test_diet_filter_in_search_and_menu(sign_up):
    client = sign_up(city="Bengaluru", diet="nonveg")
    found = all_dishes(search(client, diet="jain", limit=20))
    assert found
    assert all(dish["veg_type"] == "veg" and dish["jain_friendly"] for dish in found)
    limits = {"diet": "veg", "exclude_allergens": "peanut"}
    menu = client.get("/api/restaurants/R001/menu", params=limits).json()
    for dish in menu["dishes"]:
        is_safe = dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
        assert dish["can_order"] is is_safe


def test_misspelled_menu_filter_is_rejected(sign_up):
    params = {"allergies": "peanut"}
    assert sign_up().get("/api/restaurants/R001/menu", params=params).status_code == 422


@pytest.mark.parametrize(
    ("city", "query", "expected_names"),
    [
        ("Mumbai", "chicken biryani for two", {"Hyderabadi Chicken Biryani"}),
        ("Chennai", "egg fried rice please", {"Egg Fried Rice"}),
        ("Delhi", "panner butter masala", {"Paneer Butter Masala"}),
        ("Bengaluru", "sweets", {"Rasmalai", "Fruit Custard", "Gulab Jamun"}),
        ("Pune", "10 paneer biryanis", {"Chilli Paneer", "Kadai Paneer", "Paneer Butter Masala"}),
        ("Delhi", "dosa", set()),
        ("Bengaluru", "biryani", set()),
        ("Delhi", "pizza", set()),
        ("Delhi", "🍕", set()),
    ],
)
def test_natural_wording(sign_up, city, query, expected_names):
    result = search(sign_up(city=city), query=query, limit=20)
    found = {dish["name"].split(" (")[0] for dish in all_dishes(result)}
    if expected_names:
        assert found
        assert found <= expected_names | {"Peanut Chikki", "Chocolate Brownie"}
    else:
        assert found == set()


def test_words_without_effect_are_reported(sign_up):
    client = sign_up(city="Pune")
    assert "'biryani'" in search(client, query="paneer biryani")["note"]
    described = search(client, query="something spicy")
    assert "min_spice" in described["note"]
    assert described["restaurants"]


def test_unwanted_words_are_not_searched_for(sign_up):
    result = search(sign_up(city="Bengaluru"), query="dessert no peanuts")
    assert result["applied_limits"]["allergens"] == ["peanut"]
    assert result["restaurants"]


def test_several_unwanted_words(sign_up):
    result = search(sign_up(city="Delhi"), query="food without paneer or chicken", limit=20)
    names = " ".join(dish["name"] for dish in all_dishes(result))
    assert names
    assert "Paneer" not in names
    assert "Chicken" not in names


@pytest.mark.parametrize(
    ("query", "is_allowed"),
    [
        ("veg", lambda dish: dish["veg_type"] == "veg"),
        ("vegetarian food", lambda dish: dish["veg_type"] == "veg"),
        ("jain food", lambda dish: dish["veg_type"] == "veg" and dish["jain_friendly"]),
        ("vegan", lambda dish: dish["veg_type"] == "veg" and "dairy" not in dish["allergens"]),
    ],
)
def test_diet_words_filter_dishes(sign_up, query, is_allowed):
    dishes = all_dishes(search(sign_up(city="Delhi"), query=query, limit=20))
    assert dishes
    assert all(is_allowed(dish) for dish in dishes)


def test_restaurant_name_with_a_dish(sign_up):
    result = search(sign_up(city="Bengaluru"), query="rasmalai from Dosa Junction 7")
    assert {dish["name"].split(" (")[0] for dish in all_dishes(result)} == {"Rasmalai"}


@pytest.mark.parametrize(
    ("filters", "is_expected"),
    [
        ({"veg_only": True}, lambda dish: dish["veg_type"] == "veg"),
        ({"max_spice": 1}, lambda dish: dish["spice_level"] <= 1),
        ({"min_spice": 4}, lambda dish: dish["spice_level"] >= 4),
        ({"max_price": 200}, lambda dish: dish["price"] <= 200),
    ],
)
def test_each_dish_filter_returns_exactly_the_right_count(sign_up, filters, is_expected):
    result = search(sign_up(city="Pune"), limit=20, **filters)
    expected = [
        dish
        for dish in DISHES.values()
        if RESTAURANTS[dish["restaurant_id"]]["city"] == "Pune"
        and RESTAURANTS[dish["restaurant_id"]]["is_open"]
        and is_expected(dish)
    ]
    assert expected
    assert sum(row["matching_dish_count"] for row in result["restaurants"]) == len(expected)


def test_delivery_time_uses_the_users_own_location(sign_up):
    client = sign_up(city="Bengaluru")
    restaurant = RESTAURANTS["R001"]
    next_door = {
        "line": "x",
        "city": "Bengaluru",
        "lat": restaurant["lat"],
        "lng": restaurant["lng"],
    }
    client.patch("/api/me", json={"address": next_door})
    menu = client.get("/api/restaurants/R001/menu").json()
    assert all(dish["eta_minutes"] == dish["prep_minutes"] for dish in menu["dishes"])


def test_menu_delivery_time_includes_travel(sign_up):
    menu = sign_up(city="Bengaluru").get("/api/restaurants/R001/menu").json()
    for dish in menu["dishes"]:
        assert dish["eta_minutes"] == expected_eta(DISHES[dish["dish_id"]], "Bengaluru")
        assert dish["eta_minutes"] > dish["prep_minutes"]


def test_empty_results_explain_themselves(sign_up):
    result = search(sign_up(city="Mumbai", diet="veg"), query="chicken biryani", max_price=100)
    assert result["restaurants"] == []
    assert (
        result["left_out_dishes"]["diet_conflict"]
        == result["left_out_dishes"]["over_max_price"]
        > 0
    )
    assert "Desserts" not in result["cuisines_in_city"]


def test_full_restaurant_name_shows_its_real_menu(sign_up):
    row = search(sign_up(city="Chennai"), query="Biryani Hub 96")["restaurants"][0]
    assert (row["restaurant_id"], row["cuisine"]) == ("R096", "Seafood")


def test_untracked_allergens_are_flagged_in_search(sign_up):
    result = search(sign_up(allergens=["sesame"]))
    assert "no sesame labels" in result["applied_limits"]["warnings"][0]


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
    for menu, reason in ((far_menu, "cannot deliver"), (closed_menu, "is closed")):
        assert not any(dish["can_order"] for dish in menu["dishes"])
        assert all(reason in dish["blocked_reasons"][0] for dish in menu["dishes"])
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
    "filters",
    [
        {"max_price": -1},
        {"min_spice": 9},
        {"limit": 500},
        {"sort_by": "x"},
        {"typo": 1},
        {"max_price": 2**31},
    ],
)
def test_bad_filters_are_rejected(sign_up, filters):
    assert sign_up().get("/api/restaurants", params=filters).status_code == 422


@pytest.mark.parametrize("cuisine", ["Chinese food", "chinese", " CHINESE "])
def test_cuisine_wording(sign_up, cuisine):
    rows = search(sign_up(city="Pune"), cuisine=cuisine)["restaurants"]
    assert {row["cuisine"] for row in rows} == {"Chinese"}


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


def test_either_of_two_dishes_is_found(sign_up):
    result = sign_up().get("/api/restaurants", params={"query": "idli or dosa"}).json()
    names = {dish["name"] for entry in result["restaurants"] for dish in entry["top_dishes"]}
    assert any("Dosa" in name for name in names)
    assert all("Dosa" in name or "Idli" in name for name in names)


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"min_spice": 4, "max_spice": 1}, "no dish can fit both"),
        ({"cuisine": "Klingon"}, "No open restaurant here serves 'Klingon'. Cuisines here:"),
        ({"query": "%"}, "no words to search for"),
    ],
)
def test_filters_that_cannot_match_are_explained(sign_up, filters, expected):
    result = search(sign_up(city="Bengaluru"), **filters)
    assert result["restaurants"] == []
    assert expected in result["note"]


@pytest.mark.parametrize(
    "query", ["I am not vegetarian, butter chicken", "gulab jamun not too sweet", "not veg, dosa"]
)
def test_a_harmless_not_forbids_nothing(sign_up, query):
    limits = search(sign_up(city="Bengaluru"), query=query)["applied_limits"]
    assert (limits["diets"], limits["allergens"], limits["warnings"]) == (["nonveg"], [], [])


@pytest.mark.parametrize("query", ["no cutlery, masala dosa", "mungfali se allergy hai, dosa"])
def test_words_that_are_no_food_give_no_warning(sign_up, query):
    limits = search(sign_up(city="Bengaluru"), query=query)["applied_limits"]
    assert limits["warnings"] == []
    assert limits["allergens"] == (["peanut"] if "allergy" in query else [])


@pytest.mark.parametrize("query", ["dosa not from Chaat Hub 1", "except Chaat Hub 1, dosa"])
def test_an_unwanted_restaurant_is_left_out(sign_up, query):
    names = [row["name"] for row in search(sign_up(city="Bengaluru"), query=query)["restaurants"]]
    assert names and "Chaat Hub 1" not in names


def test_a_negative_about_the_dish_keeps_the_restaurant(sign_up):
    result = search(sign_up(city="Bengaluru"), query="not spicy dosa from Chaat Hub 1")
    assert [row["name"] for row in result["restaurants"]] == ["Chaat Hub 1"]
