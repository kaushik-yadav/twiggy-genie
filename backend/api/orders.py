import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta

from anyio.to_thread import run_sync
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from backend.api.dependencies import AccountOwner, Database, Shopper
from backend.api.streaming import NO_BUFFERING, format_event
from backend.database import SessionLocal, read_only
from backend.models import User, utc_now
from backend.schemas import PlaceOrderInput, PreviewInput, RecordId
from backend.services import orders
from backend.services.simulator import seconds_to_next_stage
from backend.views import (
    OrderOutput,
    PlaceOrderOutput,
    PreviewOutput,
    UsualOrder,
    show_order,
    show_place_result,
    show_preview,
    show_usual_order,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])

CANCEL_CHECK_SECONDS = 5
# Browsers reconnect by themselves, so a stream may end before the order is delivered.
STREAM_LIFETIME = timedelta(minutes=4)


@router.post("/preview")
def preview(body: PreviewInput, user: Shopper, db: Database) -> PreviewOutput:
    return show_preview(user, orders.preview_order(db, user, body.max_total))


@router.post("")
def place(body: PlaceOrderInput, user: Shopper, db: Database) -> PlaceOrderOutput:
    return show_place_result(orders.place_order(db, user, body.confirmation_id))


@router.get("")
def list_all(user: Shopper, db: Database) -> list[OrderOutput]:
    read_only(db)
    return [show_order(order) for order in orders.list_orders(db, user)]


@router.get("/usual")
def usual(user: Shopper, db: Database) -> UsualOrder | None:
    """What this user orders most often, or null before their first order."""
    read_only(db)
    order = orders.find_usual_order(db, user)
    return show_usual_order(order) if order else None


@router.get("/{order_id}")
def track(order_id: RecordId, user: Shopper, db: Database) -> OrderOutput:
    read_only(db)
    return show_order(orders.get_order(db, user, order_id))


@router.post("/{order_id}/cancel")
def cancel(order_id: RecordId, user: Shopper, db: Database) -> OrderOutput:
    return show_order(orders.cancel_order(db, user, order_id))


def read_order(user: User, order_id: str) -> OrderOutput:
    with SessionLocal() as db:
        return show_order(orders.get_order(db, user, order_id))


async def stream_order(user: User, order: OrderOutput) -> AsyncIterator[str]:
    """Send the order now and again each time its status changes."""
    ends_at = utc_now() + STREAM_LIFETIME
    yield format_event(order.model_dump(mode="json"))
    while order.status not in ("DELIVERED", "CANCELLED") and utc_now() < ends_at:
        next_stage = seconds_to_next_stage(order.placed_at, utc_now()) or 0
        await asyncio.sleep(min(next_stage + 0.1, CANCEL_CHECK_SECONDS))
        latest = await run_sync(read_order, user, order.order_id)
        if latest.status != order.status:
            yield format_event(latest.model_dump(mode="json"))
        order = latest


@router.get("/{order_id}/events")
def follow(order_id: RecordId, user: AccountOwner, db: Database) -> StreamingResponse:
    """Live tracking as server-sent events."""
    order = show_order(orders.get_order(db, user, order_id))
    # Hand the connection back now, or a few open streams would use up all of them.
    db.close()
    events = stream_order(user, order)
    return StreamingResponse(events, media_type="text/event-stream", headers=NO_BUFFERING)
