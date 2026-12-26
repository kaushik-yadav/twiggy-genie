from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select

from backend.models import Cart
from backend.services import carts

# R001 in Bengaluru: D0001 veg, D0002 chicken, D0005 Jain, D0010 has peanut.
VEG_DISH, CHICKEN_DISH, JAIN_DISH, PEANUT_DISH = "D0001", "D0002", "D0005", "D0010"
OTHER_RESTAURANT_DISH = "D0153"
CLOSED_RESTAURANT_DISH = "D0301"
MUMBAI_DISH = "D0026"


def add(client, dish_id, quantity=1, **options):
    body = {"dish_id": dish_id, "quantity": quantity, **options}
    return client.post("/api/cart/items", json=body)


def error_code(response):
    return response.json()["error"]["code"]


def test_add_update_and_remove(sign_up):
    client = sign_up()
    assert client.get("/api/cart").json()["items"] == []
    add(client, VEG_DISH)
    cart = add(client, VEG_DISH, 2).json()
    assert [(line["dish_id"], line["quantity"]) for line in cart["items"]] == [(VEG_DISH, 3)]
    assert cart["total"] == 343 * 3
    cart = client.put(f"/api/cart/items/{VEG_DISH}", json={"quantity": 2}).json()
    assert cart["total"] == 686
    cart = client.put(f"/api/cart/items/{VEG_DISH}", json={"quantity": 0}).json()
    assert (cart["items"], cart["total"], cart["restaurant_id"]) == ([], 0, None)


def test_eta_uses_the_slowest_dish(sign_up):
    client = sign_up()
    fast = add(client, VEG_DISH).json()["eta_minutes"]
    slow = add(client, JAIN_DISH).json()["eta_minutes"]
    assert slow - fast == 20
    # The menu's times are checked against the dataset, and include the travel time.
    menu = client.get("/api/restaurants/R001/menu").json()
    menu_times = {dish["dish_id"]: dish["eta_minutes"] for dish in menu["dishes"]}
    assert (fast, slow) == (menu_times[VEG_DISH], menu_times[JAIN_DISH])


@pytest.mark.parametrize(
    ("profile", "dish_id", "code"),
    [
        ({"allergens": ["peanut"]}, PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ({"diet": "veg"}, CHICKEN_DISH, "DIET_CONFLICT"),
        ({"diet": "eggetarian"}, CHICKEN_DISH, "DIET_CONFLICT"),
        ({"diet": "jain"}, VEG_DISH, "DIET_CONFLICT"),
        ({}, CLOSED_RESTAURANT_DISH, "RESTAURANT_CLOSED"),
        ({}, MUMBAI_DISH, "OUT_OF_DELIVERY_AREA"),
    ],
)
def test_unsafe_dishes_never_enter_the_cart(sign_up, profile, dish_id, code):
    client = sign_up(**profile)
    response = add(client, dish_id)
    assert response.status_code == 409
    assert error_code(response) == code
    assert client.get("/api/cart").json()["items"] == []


def test_allergen_named_in_chat_is_remembered(sign_up):
    client = sign_up()
    add(client, VEG_DISH, exclude_allergens=["peanuts"])
    assert error_code(add(client, PEANUT_DISH)) == "ALLERGEN_CONFLICT"


def test_allergens_named_in_chat_add_up_until_the_cart_is_cleared(sign_up):
    client = sign_up()
    add(client, VEG_DISH, exclude_allergens=["peanut"])
    assert add(client, VEG_DISH, exclude_allergens=["egg"]).json()["applied_allergens"] == [
        "egg",
        "peanut",
    ]
    assert client.get("/api/restaurants").json()["applied_limits"]["allergens"] == ["egg", "peanut"]
    assert client.delete("/api/cart").json()["applied_allergens"] == ["egg", "peanut"]
    cleared = client.delete("/api/cart", params={"forget_allergies": True})
    assert cleared.json()["applied_allergens"] == []


def test_removing_all_dishes_keeps_every_limit(sign_up):
    client = sign_up()
    add(client, VEG_DISH, exclude_allergens=["peanut"], diet="veg")
    assert client.post("/api/orders/preview", json={"max_total": 900}).status_code == 200
    emptied = client.delete("/api/cart/items").json()
    assert emptied["items"] == []
    assert emptied["applied_diets"] == ["veg"]
    assert emptied["applied_allergens"] == ["peanut"]
    assert emptied["max_total"] == 900


def test_a_preview_cannot_be_ordered_after_removing_all_dishes(sign_up):
    client = sign_up()
    add(client, VEG_DISH)
    confirmation_id = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    client.delete("/api/cart/items")
    placed = client.post("/api/orders", json={"confirmation_id": confirmation_id})
    assert placed.status_code == 409
    assert client.get("/api/orders").json() == []


def test_every_cart_change_makes_a_new_version(sign_up, db):
    client = sign_up()
    user_id = client.get("/api/me").json()["id"]
    changes = [
        lambda: add(client, VEG_DISH),
        lambda: add(client, VEG_DISH),
        lambda: add(client, "D9999", exclude_allergens=["egg"]),
        lambda: client.put(f"/api/cart/items/{VEG_DISH}", json={"quantity": 1}),
        lambda: client.delete("/api/cart"),
    ]
    versions = []
    for change in changes:
        change()
        versions.append(db.scalar(select(Cart.version).where(Cart.user_id == user_id)))
        db.commit()
    assert versions == [1, 2, 3, 4, 5]


def test_cart_has_no_delivery_time_after_moving_city(sign_up):
    client = sign_up(city="Bengaluru")
    add(client, VEG_DISH)
    client.patch("/api/me", json={"address": {"line": "1 New Road", "city": "Mumbai"}})
    cart = client.get("/api/cart").json()
    assert cart["eta_minutes"] is None
    assert "cannot deliver" in cart["problems"][0]


def test_misspelled_fields_are_rejected(sign_up):
    assert add(sign_up(), PEANUT_DISH, allergens=["peanut"]).status_code == 422


def test_diet_named_in_chat_is_enforced_until_the_order(sign_up):
    client = sign_up(diet="nonveg")
    add(client, JAIN_DISH, diet="Jain")
    assert error_code(add(client, VEG_DISH)) == "DIET_CONFLICT"
    assert client.get("/api/cart").json()["applied_diets"] == ["jain"]


def test_diet_named_in_chat_cannot_loosen_the_profile(sign_up):
    assert error_code(add(sign_up(diet="veg"), CHICKEN_DISH, diet="nonveg")) == "DIET_CONFLICT"


def test_allergen_is_remembered_even_when_the_dish_is_refused(sign_up):
    client = sign_up()
    refused = add(client, PEANUT_DISH, exclude_allergens=["peanuts"])
    assert error_code(refused) == "ALLERGEN_CONFLICT"
    assert error_code(add(client, PEANUT_DISH)) == "ALLERGEN_CONFLICT"
    menu = client.get("/api/restaurants/R001/menu").json()
    assert menu["applied_allergens"] == ["peanut"]
    assert not any(dish["can_order"] for dish in menu["dishes"] if "peanut" in dish["allergens"])


def test_allergen_is_remembered_after_any_kind_of_refusal(sign_up):
    first = sign_up()
    add(first, VEG_DISH)
    refused = add(first, OTHER_RESTAURANT_DISH, exclude_allergens=["peanut"])
    assert error_code(refused) == "DIFFERENT_RESTAURANT"
    assert error_code(add(first, PEANUT_DISH)) == "ALLERGEN_CONFLICT"

    second = sign_up()
    refused = add(second, "D9999", exclude_allergens=["peanut"])
    assert error_code(refused) == "DISH_NOT_FOUND"
    assert error_code(add(second, PEANUT_DISH)) == "ALLERGEN_CONFLICT"


def test_named_allergen_survives_a_clear_during_an_add(sign_up, monkeypatch):
    client = sign_up()
    real_get_cart = carts.get_cart
    calls = []

    def get_cart_after_a_clear(db, user, lock=False):
        calls.append(user.id)
        if len(calls) == 1:
            client.delete("/api/cart")
        return real_get_cart(db, user, lock)

    monkeypatch.setattr(carts, "get_cart", get_cart_after_a_clear)
    refused = add(client, PEANUT_DISH, exclude_allergens=["peanut"])
    # One lock for the add and one for the clear, so a clear can only come before or after an add.
    assert len(calls) == 2
    assert error_code(refused) == "ALLERGEN_CONFLICT"
    assert client.get("/api/cart").json()["applied_allergens"] == ["peanut"]


def test_reading_a_cart_while_it_changes(sign_up):
    client = sign_up()
    restaurant_of = {VEG_DISH: "R001", OTHER_RESTAURANT_DISH: "R007"}

    def swap(number):
        dish_id = VEG_DISH if number % 2 else OTHER_RESTAURANT_DISH
        return add(client, dish_id, replace_cart=True)

    def read(_):
        return client.get("/api/cart")

    with ThreadPoolExecutor(6) as pool:
        swaps = pool.map(swap, range(10))
        reads = list(pool.map(read, range(20)))
        assert all(response.status_code == 200 for response in swaps)
    for response in reads:
        assert response.status_code == 200
        cart = response.json()
        assert {restaurant_of[line["dish_id"]] for line in cart["items"]} <= {cart["restaurant_id"]}


def test_a_burst_of_requests_does_not_stall(sign_up):
    client = sign_up()
    with ThreadPoolExecutor(70) as pool:
        responses = list(pool.map(lambda _: client.get("/api/restaurants/R001/menu"), range(70)))
    assert {response.status_code for response in responses} == {200}


@pytest.mark.parametrize("allergen", ["shell fish", "prawns", "shelfish"])
def test_loose_allergen_wording_still_protects(sign_up, allergen):
    client = sign_up(city="Chennai", allergens=[allergen])
    assert error_code(add(client, "D0581")) == "ALLERGEN_CONFLICT"


def test_allergen_named_later_blocks_the_preview(sign_up):
    client = sign_up()
    add(client, PEANUT_DISH)
    cart = add(client, VEG_DISH, exclude_allergens=["peanut"]).json()
    assert cart["problems"] == ["Lemon Rice (Regular) contains peanut."]
    assert error_code(client.post("/api/orders/preview", json={})) == "ALLERGEN_CONFLICT"


def test_one_restaurant_per_cart(sign_up):
    client = sign_up()
    add(client, VEG_DISH)
    assert error_code(add(client, OTHER_RESTAURANT_DISH)) == "DIFFERENT_RESTAURANT"
    cart = add(client, OTHER_RESTAURANT_DISH, replace_cart=True).json()
    assert [line["dish_id"] for line in cart["items"]] == [OTHER_RESTAURANT_DISH]


def test_refused_replacement_keeps_the_old_cart(sign_up):
    client = sign_up(allergens=["dairy"])
    add(client, VEG_DISH)
    response = add(client, OTHER_RESTAURANT_DISH, replace_cart=True)
    assert error_code(response) == "ALLERGEN_CONFLICT"
    assert client.get("/api/cart").json()["items"][0]["dish_id"] == VEG_DISH


@pytest.mark.parametrize("quantity", [0, -1, 51, 1.5, "many"])
def test_bad_quantities(sign_up, quantity):
    assert add(sign_up(), VEG_DISH, quantity).status_code == 422


def test_repeated_adds_cannot_pass_the_quantity_limit(sign_up):
    client = sign_up()
    add(client, VEG_DISH, 50)
    assert error_code(add(client, VEG_DISH, 1)) == "QUANTITY_LIMIT"


def test_unknown_dishes(sign_up):
    client = sign_up()
    assert error_code(add(client, "D9999")) == "DISH_NOT_FOUND"
    missing = client.put(f"/api/cart/items/{VEG_DISH}", json={"quantity": 1})
    assert error_code(missing) == "NOT_IN_CART"


def test_carts_are_private(sign_up):
    owner, stranger = sign_up(), sign_up()
    add(owner, VEG_DISH)
    assert stranger.get("/api/cart").json()["items"] == []


def test_web_and_mcp_token_share_one_cart(sign_up, new_client):
    web = sign_up()
    assistant = new_client()
    token = web.post("/api/tokens", json={}).json()["token"]
    assistant.headers["authorization"] = f"Bearer {token}"
    add(assistant, VEG_DISH)
    assert web.get("/api/cart").json()["total"] == 343


def test_a_new_diet_in_the_account_replaces_the_one_from_chat(sign_up):
    client = sign_up(diet="veg")
    client.get("/api/restaurants", params={"diet": "jain"})
    client.patch("/api/me", json={"diet": "nonveg"})
    assert client.get("/api/cart").json()["applied_diets"] == ["nonveg"]


def test_a_new_chat_drops_the_diet_and_price_but_no_allergy(sign_up):
    client = sign_up()
    dosa = {"dish_id": "D0001", "diet": "veg", "exclude_allergens": ["peanut"]}
    client.post("/api/cart/items", json=dosa)
    cart = client.delete("/api/cart/limits").json()
    assert cart["applied_diets"] == ["nonveg"]
    assert cart["applied_allergens"] == ["peanut"]
    assert len(cart["items"]) == 1


def test_chosen_limits_replace_the_ones_named_in_chat(sign_up):
    client = sign_up(diet="veg", allergens=["peanut"])
    client.post("/api/cart/items", json={"dish_id": "D0001", "exclude_allergens": ["soy"]})
    chosen = {"diet": "jain", "allergens": ["egg"], "max_total": 400}
    cart = client.put("/api/cart/limits", json=chosen).json()
    assert cart["applied_diets"] == ["jain", "veg"]
    assert cart["applied_allergens"] == ["egg", "peanut"]
    assert cart["max_total"] == 400


def test_choosing_a_price_keeps_everything_else(sign_up):
    client = sign_up(diet="jain")
    client.put("/api/cart/limits", json={"diet": "veg", "allergens": ["soy"]})
    cart = client.put("/api/cart/limits", json={"max_total": 300}).json()
    assert cart["applied_diets"] == ["jain", "veg"]
    assert cart["applied_allergens"] == ["soy"]
    assert cart["max_total"] == 300


def test_an_assistant_cannot_take_back_limits(new_client, get_token):
    headers = {"Authorization": f"Bearer {get_token()}"}
    client = new_client()
    assert client.put("/api/cart/limits", json={}, headers=headers).status_code == 401
    assert client.delete("/api/cart/limits", headers=headers).status_code == 401


def test_chosen_limits_never_loosen_the_account(sign_up):
    client = sign_up(diet="veg", allergens=["peanut"])
    cart = client.put("/api/cart/limits", json={"diet": "nonveg", "allergens": []}).json()
    assert cart["applied_allergens"] == ["peanut"]
    assert error_code(add(client, CHICKEN_DISH)) == "DIET_CONFLICT"
    assert error_code(add(client, PEANUT_DISH)) == "ALLERGEN_CONFLICT"


def test_chosen_limits_stop_an_older_preview(sign_up):
    client = sign_up()
    add(client, VEG_DISH)
    preview = client.post("/api/orders/preview", json={}).json()
    client.put("/api/cart/limits", json={"allergens": ["sesame"]})
    body = {"confirmation_id": preview["confirmation_id"]}
    assert client.post("/api/orders", json=body).status_code == 409


@pytest.mark.parametrize(
    "body", [{"diet": "keto"}, {"max_total": 0}, {"max_total": "NaN"}, {"allergens": ["x" * 41]}]
)
def test_wrong_chosen_limits_are_refused(sign_up, body):
    assert sign_up().put("/api/cart/limits", json=body).status_code == 422
