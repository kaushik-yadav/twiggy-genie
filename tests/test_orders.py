from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from backend.database import SessionLocal
from backend.errors import TwiggyError
from backend.models import Confirmation, Dish, Order, Restaurant, User, utc_now
from backend.seed import load_rows
from backend.services.orders import place_order, preview_order
from backend.services.simulator import stage_at
from tests.test_cart import CHICKEN_DISH, PEANUT_DISH, VEG_DISH, add, error_code

RESTAURANTS = {row["id"]: row for row in load_rows("restaurants.json")}
PRICE_100_DISH = next(
    row
    for row in load_rows("dishes.json")
    if row["price"] == 100 and RESTAURANTS[row["restaurant_id"]]["is_open"]
)
PRICE_100_CITY = RESTAURANTS[PRICE_100_DISH["restaurant_id"]]["city"]


def preview(client, **body):
    return client.post("/api/orders/preview", json=body)


def place(client, confirmation_id):
    return client.post("/api/orders", json={"confirmation_id": confirmation_id})


def order_one_dish(client):
    add(client, VEG_DISH)
    return place(client, preview(client).json()["confirmation_id"]).json()["order"]


def test_confirmation_lasts_ten_minutes(sign_up):
    client = sign_up(budget=343)
    add(client, VEG_DISH)
    shown = preview(client).json()
    remaining = datetime.fromisoformat(shown["expires_at"]) - utc_now()
    assert timedelta(minutes=9) < remaining <= timedelta(minutes=10)
    # The total equals the budget exactly, so there is nothing to warn about.
    assert shown["warnings"] == []


def test_order_history_is_newest_first(sign_up):
    client = sign_up()
    first, second = (order_one_dish(client)["order_id"] for _ in range(2))
    assert [order["order_id"] for order in client.get("/api/orders").json()] == [second, first]


def test_preview_then_place(sign_up):
    client = sign_up(budget=500)
    add(client, VEG_DISH, 2)
    shown = preview(client).json()
    assert shown["cart"]["total"] == 686
    assert shown["delivery_address"] == "1 Test Street, Bengaluru"
    assert "usual budget" in shown["warnings"][0]
    result = place(client, shown["confirmation_id"]).json()
    assert result["status"] == "placed"
    assert (result["order"]["status"], result["order"]["total"]) == ("PLACED", 686)
    assert client.get("/api/cart").json()["items"] == []


def test_made_up_confirmation_ids_fail(sign_up):
    client = sign_up()
    add(client, VEG_DISH)
    for fake in ("", "yes", "conf_123", "' or 1=1 --"):
        assert error_code(place(client, fake)) == "CONFIRMATION_INVALID"
    assert client.get("/api/orders").json() == []


def test_confirmation_works_once(sign_up):
    client = sign_up()
    add(client, VEG_DISH)
    confirmation_id = preview(client).json()["confirmation_id"]
    order_id = place(client, confirmation_id).json()["order"]["order_id"]
    replay = place(client, confirmation_id)
    assert error_code(replay) == "CONFIRMATION_USED"
    assert replay.json()["error"]["details"]["order_id"] == order_id


def test_another_users_confirmation_fails(sign_up):
    owner, thief = sign_up(), sign_up()
    for client in (owner, thief):
        add(client, VEG_DISH)
    stolen_id = preview(owner).json()["confirmation_id"]
    assert error_code(place(thief, stolen_id)) == "CONFIRMATION_INVALID"


def test_expired_confirmation_fails(sign_up, db):
    client = sign_up()
    add(client, VEG_DISH)
    confirmation_id = preview(client).json()["confirmation_id"]
    db.execute(
        update(Confirmation).where(Confirmation.id == confirmation_id).values(expires_at=utc_now())
    )
    db.commit()
    assert error_code(place(client, confirmation_id)) == "CONFIRMATION_EXPIRED"


def test_cart_change_after_preview_fails_even_when_undone(sign_up):
    client = sign_up()
    add(client, VEG_DISH)
    confirmation_id = preview(client).json()["confirmation_id"]
    for quantity in (2, 1):
        client.put(f"/api/cart/items/{VEG_DISH}", json={"quantity": quantity})
    assert error_code(place(client, confirmation_id)) == "PREVIEW_OUTDATED"


def test_only_the_latest_preview_counts(sign_up):
    client = sign_up()
    add(client, VEG_DISH)
    first, second = (preview(client).json()["confirmation_id"] for _ in range(2))
    assert error_code(place(client, first)) == "CONFIRMATION_INVALID"
    assert place(client, second).json()["status"] == "placed"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"allergens": ["peanut"]}, "ALLERGEN_CONFLICT"),
        ({"address": {"line": "9 New Road", "city": "Bengaluru"}}, "PREVIEW_OUTDATED"),
        ({"address": {"line": "1 Test Street", "city": "Pune"}}, "PREVIEW_OUTDATED"),
        (
            {"address": {"line": "1 Test Street", "city": "Bengaluru", "lat": 13.0, "lng": 77.6}},
            "PREVIEW_OUTDATED",
        ),
    ],
)
def test_profile_change_after_preview_stops_the_order(sign_up, change, code):
    client = sign_up()
    add(client, PEANUT_DISH)
    confirmation_id = preview(client).json()["confirmation_id"]
    client.patch("/api/me", json=change)
    assert error_code(place(client, confirmation_id)) == code
    assert client.get("/api/orders").json() == []


def test_diet_change_stops_preview_and_order(sign_up):
    client = sign_up(diet="nonveg")
    add(client, CHICKEN_DISH)
    confirmation_id = preview(client).json()["confirmation_id"]
    client.patch("/api/me", json={"diet": "veg"})
    assert error_code(place(client, confirmation_id)) == "DIET_CONFLICT"
    assert error_code(preview(client)) == "DIET_CONFLICT"


@pytest.mark.parametrize("step", ["preview", "place"])
def test_order_uses_the_newest_profile(sign_up, step):
    """Another request adds an allergen after this one has already loaded the user."""
    client = sign_up()
    add(client, PEANUT_DISH)
    confirmation_id = preview(client).json()["confirmation_id"]
    user_id = client.get("/api/me").json()["id"]
    with SessionLocal() as slow_request:
        user = slow_request.get(User, user_id)
        assert user.address.city == "Bengaluru"
        slow_request.commit()
        client.patch("/api/me", json={"allergens": ["peanut"]})
        with pytest.raises(TwiggyError) as refusal:
            if step == "preview":
                preview_order(slow_request, user, None)
            else:
                place_order(slow_request, user, confirmation_id)
    assert refusal.value.code == "ALLERGEN_CONFLICT"


def place_after_change(client, db, confirmation_id, change) -> str:
    """Try to order after a catalogue change that is never committed, so no other test sees it."""
    user = db.get(User, client.get("/api/me").json()["id"])
    db.execute(change)
    with pytest.raises(TwiggyError) as refusal:
        place_order(db, user, confirmation_id)
    db.rollback()
    assert client.get("/api/orders").json() == []
    return refusal.value.code


def test_price_change_after_preview_stops_the_order(sign_up, db):
    client = sign_up(city="Chennai")
    dish = next(row for row in load_rows("dishes.json") if row["restaurant_id"] == "R090")
    add(client, dish["id"])
    confirmation_id = preview(client).json()["confirmation_id"]
    change = update(Dish).where(Dish.id == dish["id"]).values(price=dish["price"] + 1)
    assert place_after_change(client, db, confirmation_id, change) == "PREVIEW_OUTDATED"


def test_tracking_shows_each_stage(sign_up, db):
    client = sign_up()
    order_id = order_one_dish(client)["order_id"]
    for age, stage, reached in (
        (45, "ACCEPTED", 2),
        (200, "OUT_FOR_DELIVERY", 4),
        (400, "DELIVERED", 5),
    ):
        placed_at = utc_now() - timedelta(seconds=age)
        db.execute(update(Order).where(Order.id == order_id).values(placed_at=placed_at))
        db.commit()
        order = client.get(f"/api/orders/{order_id}").json()
        assert order["status"] == stage
        assert sum(step["reached"] for step in order["timeline"]) == reached


def test_restaurant_closing_after_preview_stops_the_order(sign_up, db):
    client = sign_up(city="Chennai")
    dish_id = next(row["id"] for row in load_rows("dishes.json") if row["restaurant_id"] == "R120")
    add(client, dish_id)
    confirmation_id = preview(client).json()["confirmation_id"]
    change = update(Restaurant).where(Restaurant.id == "R120").values(is_open=False)
    assert place_after_change(client, db, confirmation_id, change) == "RESTAURANT_CLOSED"


def test_exactly_2000_needs_one_confirmation(sign_up):
    client = sign_up(city=PRICE_100_CITY)
    add(client, PRICE_100_DISH["id"], 20)
    shown = preview(client).json()
    assert (shown["cart"]["total"], shown["needs_second_confirmation"]) == (2000, False)
    assert place(client, shown["confirmation_id"]).json()["status"] == "placed"


def test_above_2000_asks_again(sign_up):
    client = sign_up(city=PRICE_100_CITY)
    add(client, PRICE_100_DISH["id"], 21)
    first_id = preview(client).json()["confirmation_id"]
    asked_again = place(client, first_id).json()
    assert (asked_again["status"], asked_again["order"]) == ("needs_second_confirmation", None)
    assert client.get("/api/orders").json() == []
    assert error_code(place(client, first_id)) == "CONFIRMATION_USED"
    assert place(client, asked_again["confirmation_id"]).json()["status"] == "placed"


def test_second_confirmation_does_not_cover_a_bigger_cart(sign_up):
    client = sign_up(city=PRICE_100_CITY)
    add(client, PRICE_100_DISH["id"], 21)
    second_id = place(client, preview(client).json()["confirmation_id"]).json()["confirmation_id"]
    add(client, PRICE_100_DISH["id"], 20)
    assert error_code(place(client, second_id)) == "PREVIEW_OUTDATED"


def test_stated_limit_is_enforced(sign_up):
    client = sign_up()
    add(client, VEG_DISH)
    assert error_code(preview(client, max_total=342)) == "OVER_LIMIT"
    assert preview(client, max_total=343).status_code == 200


def test_refused_limit_cancels_the_older_preview(sign_up):
    client = sign_up()
    add(client, VEG_DISH, 2)
    older_id = preview(client).json()["confirmation_id"]
    assert error_code(preview(client, max_total=300)) == "OVER_LIMIT"
    assert error_code(place(client, older_id)) == "CONFIRMATION_INVALID"


def test_empty_cart_has_no_preview(sign_up):
    assert error_code(preview(sign_up())) == "CART_EMPTY"


def test_untracked_allergen_gives_a_warning(sign_up):
    client = sign_up(allergens=["mustard"])
    add(client, VEG_DISH)
    assert "no mustard labels" in preview(client).json()["warnings"][0]


def test_simultaneous_requests_create_one_order(sign_up, db):
    client = sign_up()
    add(client, VEG_DISH)
    confirmation_id = preview(client).json()["confirmation_id"]
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda _: place(client, confirmation_id), range(6)))
    assert sorted(response.status_code for response in responses) == [200] + [409] * 5
    count = select(func.count()).where(Order.confirmation_id == confirmation_id)
    assert db.scalar(count) == 1


def test_simultaneous_second_confirmations_create_one_order(sign_up):
    client = sign_up(city=PRICE_100_CITY)
    add(client, PRICE_100_DISH["id"], 21)
    second_id = place(client, preview(client).json()["confirmation_id"]).json()["confirmation_id"]
    with ThreadPoolExecutor(4) as pool:
        responses = list(pool.map(lambda _: place(client, second_id), range(4)))
    assert sorted(response.status_code for response in responses) == [200] + [409] * 3
    assert len(client.get("/api/orders").json()) == 1


def test_simultaneous_adds_are_all_counted(sign_up):
    client = sign_up()
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda _: add(client, VEG_DISH), range(6)))
    assert client.get("/api/cart").json()["items"][0]["quantity"] == 6


@pytest.mark.parametrize(
    ("seconds", "stage"),
    [
        (-5, "PLACED"),
        (0, "PLACED"),
        (29, "PLACED"),
        (30, "ACCEPTED"),
        (90, "PREPARING"),
        (180, "OUT_FOR_DELIVERY"),
        (300, "DELIVERED"),
        (99999, "DELIVERED"),
    ],
)
def test_simulator_stages(seconds, stage):
    placed_at = datetime(2026, 12, 23, tzinfo=UTC)
    assert stage_at(placed_at, None, placed_at + timedelta(seconds=seconds)) == stage


@pytest.mark.parametrize(("age", "allowed"), [(0, True), (60, True), (100, False), (400, False)])
def test_cancel_window(sign_up, db, age, allowed):
    client = sign_up()
    order_id = order_one_dish(client)["order_id"]
    placed_at = utc_now() - timedelta(seconds=age)
    db.execute(update(Order).where(Order.id == order_id).values(placed_at=placed_at))
    db.commit()
    response = client.post(f"/api/orders/{order_id}/cancel")
    assert (response.status_code == 200) is allowed
    if allowed:
        assert client.get(f"/api/orders/{order_id}").json()["status"] == "CANCELLED"
        assert error_code(client.post(f"/api/orders/{order_id}/cancel")) == "CANNOT_CANCEL"


def test_orders_are_private(sign_up):
    owner, stranger = sign_up(), sign_up()
    order_id = order_one_dish(owner)["order_id"]
    assert stranger.get(f"/api/orders/{order_id}").status_code == 404
    assert stranger.post(f"/api/orders/{order_id}/cancel").status_code == 404
    assert stranger.get("/api/orders").json() == []
    assert owner.get(f"/api/orders/{order_id}").json()["status"] == "PLACED"


def test_a_script_cannot_fill_the_database_with_orders(sign_up, monkeypatch):
    monkeypatch.setattr("backend.services.orders.ORDERS_PER_DAY", 1)
    client = sign_up()
    for number in range(3):
        assert error_code(place(client, f"made-up-{number}")) == "CONFIRMATION_INVALID"
    # Failed attempts used up nothing.
    assert order_one_dish(client)["status"] == "PLACED"
    add(client, VEG_DISH)
    refused = place(client, preview(client).json()["confirmation_id"])
    assert (refused.status_code, error_code(refused)) == (429, "RATE_LIMITED")
