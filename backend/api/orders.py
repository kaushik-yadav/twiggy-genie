from fastapi import APIRouter

from backend.api.dependencies import Database, Shopper
from backend.schemas import PlaceOrderInput, PreviewInput, RecordId
from backend.services import orders
from backend.views import (
    OrderOutput,
    PlaceOrderOutput,
    PreviewOutput,
    show_order,
    show_place_result,
    show_preview,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
def preview(body: PreviewInput, user: Shopper, db: Database) -> PreviewOutput:
    return show_preview(user, orders.preview_order(db, user, body.max_total))


@router.post("")
def place(body: PlaceOrderInput, user: Shopper, db: Database) -> PlaceOrderOutput:
    return show_place_result(orders.place_order(db, user, body.confirmation_id))


@router.get("")
def list_all(user: Shopper, db: Database) -> list[OrderOutput]:
    return [show_order(order) for order in orders.list_orders(db, user)]


@router.get("/{order_id}")
def track(order_id: RecordId, user: Shopper, db: Database) -> OrderOutput:
    return show_order(orders.get_order(db, user, order_id))


@router.post("/{order_id}/cancel")
def cancel(order_id: RecordId, user: Shopper, db: Database) -> OrderOutput:
    return show_order(orders.cancel_order(db, user, order_id))
