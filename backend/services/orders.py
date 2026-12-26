import secrets
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.errors import TwiggyError
from backend.models import Cart, Confirmation, Order, OrderItem, User, utc_now
from backend.services.accounts import DEMO_EMAILS, lock_profile
from backend.services.carts import (
    cancel_unused_confirmations,
    cart_eta,
    cart_total,
    empty_cart,
    find_cart_blocks,
    get_cart,
    list_cart_warnings,
    raise_first_block,
    save_price_limit,
)
from backend.services.rate_limit import Limit, add_to_counts, raise_rate_limited
from backend.services.simulator import CANCELLABLE_STAGES, stage_at

CONFIRMATION_LIFETIME = timedelta(minutes=10)
SECOND_CONFIRMATION_ABOVE = 2000
# Stops a script from filling the database. Many visitors share a demo account.
ORDERS_PER_DAY = 50
DEMO_ORDERS_PER_DAY = 2000


@dataclass
class Preview:
    cart: Cart
    confirmation: Confirmation
    eta_minutes: int
    warnings: list[str]


@dataclass
class PlaceResult:
    """Either a placed order, or a new confirmation when the user must be asked again."""

    order: Order | None = None
    second_confirmation: Confirmation | None = None


def format_address(user: User) -> str:
    return f"{user.address.line}, {user.address.city}"


def needs_second_confirmation(total: int) -> bool:
    return total > SECOND_CONFIRMATION_ABOVE


def create_confirmation(db: Session, user: User, cart: Cart, is_second_step: bool) -> Confirmation:
    """Issue a new id and cancel older unused ones, so only the latest preview counts."""
    cancel_unused_confirmations(db, user)
    confirmation = Confirmation(
        id=f"conf_{secrets.token_urlsafe(24)}",
        user_id=user.id,
        cart_version=cart.version,
        total=cart_total(cart),
        delivery_address=format_address(user),
        delivery_lat=user.address.lat,
        delivery_lng=user.address.lng,
        is_second_step=is_second_step,
        expires_at=utc_now() + CONFIRMATION_LIFETIME,
    )
    db.add(confirmation)
    return confirmation


def list_warnings(user: User, cart: Cart, total: int) -> list[str]:
    warnings = list_cart_warnings(user, cart)
    if needs_second_confirmation(total):
        warnings.append(
            f"The total is above Rs {SECOND_CONFIRMATION_ABOVE}, so you will be asked twice."
        )
    return warnings


def preview_order(db: Session, user: User, max_total: int | None) -> Preview:
    """Check the whole cart and issue a confirmation id for exactly this cart.

    A price limit stays on until a new one, an order or clear_cart replaces it.
    """
    if max_total is not None:
        # Saved first, so it holds even if this preview fails for another reason.
        save_price_limit(db, user, max_total)
    cart = get_cart(db, user, lock=True)
    lock_profile(db, user)
    if not cart.items:
        raise TwiggyError("CART_EMPTY", "Your cart is empty.", 409)
    raise_first_block(find_cart_blocks(cart, user))
    total = cart_total(cart)
    if cart.max_total is not None and total > cart.max_total:
        details = {"total": total, "max_total": cart.max_total}
        message = f"The total is Rs {total}, above the user's limit of Rs {cart.max_total}. "
        message += "Only if the user agrees to pay more, send their new limit as max_total."
        raise TwiggyError("OVER_LIMIT", message, 409, details)
    confirmation = create_confirmation(db, user, cart, is_second_step=False)
    db.commit()
    return Preview(cart, confirmation, cart_eta(cart, user), list_warnings(user, cart, total))


def find_confirmation(db: Session, user: User, confirmation_id: str) -> Confirmation:
    """Load a confirmation and reject it unless it is this user's, unused and unexpired."""
    statement = select(Confirmation).where(
        Confirmation.id == confirmation_id, Confirmation.user_id == user.id
    )
    confirmation = db.scalar(statement.with_for_update())
    if confirmation is None:
        message = "This confirmation id is not valid. Call preview_order to get a new one."
        raise TwiggyError("CONFIRMATION_INVALID", message, 409)
    if confirmation.used_at is not None:
        order_id = db.scalar(select(Order.id).where(Order.confirmation_id == confirmation.id))
        message = f"This already placed order {order_id}. Do not order again."
        if order_id is None:
            message = (
                "This id was only the first of two confirmations and did not place an order. "
                "Check track_order before trying again, so nothing is ordered twice."
            )
        raise TwiggyError("CONFIRMATION_USED", message, 409, {"order_id": order_id})
    if confirmation.expires_at <= utc_now():
        message = "This confirmation id has expired. Call preview_order again."
        raise TwiggyError("CONFIRMATION_EXPIRED", message, 409)
    return confirmation


def check_nothing_changed(cart: Cart, user: User, confirmation: Confirmation) -> None:
    same_cart = cart.version == confirmation.cart_version
    same_total = cart_total(cart) == confirmation.total
    same_address = format_address(user) == confirmation.delivery_address
    same_location = (user.address.lat, user.address.lng) == (
        confirmation.delivery_lat,
        confirmation.delivery_lng,
    )
    if not (same_cart and same_total and same_address and same_location):
        message = "The cart, price or address changed after the preview. Call preview_order again."
        raise TwiggyError("PREVIEW_OUTDATED", message, 409)


def count_order(db: Session, user: User) -> None:
    """Saved together with the order, so a refused attempt never uses up the daily limit."""
    most = DEMO_ORDERS_PER_DAY if user.email in DEMO_EMAILS else ORDERS_PER_DAY
    if add_to_counts(db, [Limit(f"orders:{user.id}", most, window_seconds=86_400)]):
        db.rollback()
        raise_rate_limited()


def place_order(db: Session, user: User, confirmation_id: str) -> PlaceResult:
    """Turn a valid confirmation into an order, once. The cart lock blocks double orders."""
    cart = get_cart(db, user, lock=True)
    lock_profile(db, user)
    confirmation = find_confirmation(db, user, confirmation_id)
    check_nothing_changed(cart, user, confirmation)
    raise_first_block(find_cart_blocks(cart, user))

    confirmation.used_at = utc_now()
    if needs_second_confirmation(confirmation.total) and not confirmation.is_second_step:
        db.flush()
        second = create_confirmation(db, user, cart, is_second_step=True)
        db.commit()
        return PlaceResult(second_confirmation=second)

    order = Order(
        id=f"TW{secrets.token_hex(5).upper()}",
        user_id=user.id,
        restaurant=cart.restaurant,
        confirmation_id=confirmation.id,
        total=confirmation.total,
        eta_minutes=cart_eta(cart, user),
        delivery_address=confirmation.delivery_address,
        delivery_lat=confirmation.delivery_lat,
        delivery_lng=confirmation.delivery_lng,
        items=[
            OrderItem(
                dish_id=item.dish_id,
                name=item.dish.name,
                unit_price=item.dish.price,
                quantity=item.quantity,
            )
            for item in cart.items
        ],
    )
    db.add(order)
    empty_cart(cart)
    count_order(db, user)
    db.commit()
    return PlaceResult(order=order)


def get_order(db: Session, user: User, order_id: str | None, lock: bool = False) -> Order:
    """Find one of the user's own orders. Without an id, use the latest."""
    statement = select(Order).where(Order.user_id == user.id)
    if order_id is not None:
        statement = statement.where(Order.id == order_id.strip().upper())
    statement = statement.order_by(Order.placed_at.desc()).limit(1)
    if lock:
        statement = statement.with_for_update()
    order = db.scalar(statement)
    if order is None:
        message = "No such order. Leave the id out to track the latest one."
        if order_id is None:
            message = "This user has no orders yet."
        raise TwiggyError("ORDER_NOT_FOUND", message, 404)
    return order


def list_orders(db: Session, user: User, limit: int = 20) -> list[Order]:
    statement = select(Order).where(Order.user_id == user.id)
    statement = statement.options(joinedload(Order.restaurant), joinedload(Order.items))
    newest_first = statement.order_by(Order.placed_at.desc()).limit(limit)
    return list(db.scalars(newest_first).unique())


def find_usual_order(db: Session, user: User) -> Order | None:
    """The dishes this user orders together most often in their city. The latest one wins a tie."""
    recent = [
        order
        for order in list_orders(db, user)
        if order.cancelled_at is None and order.restaurant.city == user.address.city
    ]
    if not recent:
        return None
    dish_sets = [frozenset(item.dish_id for item in order.items) for order in recent]
    favourite = Counter(dish_sets).most_common(1)[0][0]
    return recent[dish_sets.index(favourite)]


def cancel_order(db: Session, user: User, order_id: str) -> Order:
    """Cancel an order that the kitchen has not started."""
    order = get_order(db, user, order_id, lock=True)
    now = utc_now()
    stage = stage_at(order.placed_at, order.cancelled_at, now)
    if stage not in CANCELLABLE_STAGES:
        message = f"This order is {stage} and can no longer be cancelled."
        raise TwiggyError("CANNOT_CANCEL", message, 409)
    order.cancelled_at = now
    db.commit()
    return order
