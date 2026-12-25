import json
from datetime import timedelta

from sqlalchemy import update

from backend.database import engine
from backend.models import Order, utc_now
from backend.services.simulator import seconds_to_next_stage


def place_order(client, dish_id: str, quantity: int = 1) -> str:
    body = {"dish_id": dish_id, "quantity": quantity, "replace_cart": True}
    assert client.post("/api/cart/items", json=body).status_code == 200
    preview = client.post("/api/orders/preview", json={}).json()
    placed = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]})
    return placed.json()["order"]["order_id"]


def move_back(db, order_id: str, seconds: float) -> None:
    placed_at = utc_now() - timedelta(seconds=seconds)
    db.execute(update(Order).where(Order.id == order_id).values(placed_at=placed_at))
    db.commit()


def read_statuses(response) -> list[str]:
    lines = [line for line in response.text.split("\n") if line.startswith("data: ")]
    return [json.loads(line.removeprefix("data: "))["status"] for line in lines]


def test_a_status_change_is_pushed(sign_up, db):
    client = sign_up()
    order_id = place_order(client, "D0001")
    move_back(db, order_id, 297)
    response = client.get(f"/api/orders/{order_id}/events")
    assert read_statuses(response) == ["OUT_FOR_DELIVERY", "DELIVERED"]


def test_an_open_stream_holds_no_database_connection(sign_up, db, monkeypatch):
    client = sign_up()
    order_id = place_order(client, "D0001")
    move_back(db, order_id, 298)
    held = []

    def watched(placed_at, now):
        held.append(engine.pool.checkedout())
        return seconds_to_next_stage(placed_at, now)

    monkeypatch.setattr("backend.api.orders.seconds_to_next_stage", watched)
    client.get(f"/api/orders/{order_id}/events")
    assert held and set(held) == {0}


def test_a_finished_order_is_sent_once(sign_up):
    client = sign_up()
    order_id = place_order(client, "D0001")
    client.post(f"/api/orders/{order_id}/cancel")
    assert read_statuses(client.get(f"/api/orders/{order_id}/events")) == ["CANCELLED"]


def test_a_stranger_cannot_follow_an_order(sign_up):
    order_id = place_order(sign_up(), "D0001")
    assert sign_up().get(f"/api/orders/{order_id}/events").status_code == 404


def test_seconds_to_next_stage():
    now = utc_now()
    assert seconds_to_next_stage(now, now) == 30
    assert seconds_to_next_stage(now - timedelta(seconds=100), now) == 80
    assert seconds_to_next_stage(now - timedelta(seconds=300), now) is None


def test_the_usual_order_is_the_most_frequent_one(sign_up):
    client = sign_up()
    assert client.get("/api/orders/usual").json() is None
    place_order(client, "D0001", quantity=2)
    place_order(client, "D0001")
    place_order(client, "D0002")
    usual = client.get("/api/orders/usual").json()
    assert [item["dish_id"] for item in usual["items"]] == ["D0001"]
    assert usual["items"][0]["quantity"] == 1


def test_cancelled_orders_are_not_usual(sign_up):
    client = sign_up()
    order_id = place_order(client, "D0001")
    client.post(f"/api/orders/{order_id}/cancel")
    assert client.get("/api/orders/usual").json() is None
