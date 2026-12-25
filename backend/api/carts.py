from fastapi import APIRouter

from backend.api.dependencies import Database, Shopper
from backend.schemas import AddToCartInput, CartItemUpdate, RecordId
from backend.services import carts
from backend.views import CartOutput, show_cart

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
def view(user: Shopper, db: Database) -> CartOutput:
    # The lock stops a change arriving between reading the cart and reading its dishes.
    return show_cart(user, carts.get_cart(db, user, lock=True))


@router.post("/items")
def add_item(body: AddToCartInput, user: Shopper, db: Database) -> CartOutput:
    cart = carts.add_to_cart(db, user, **body.model_dump())
    return show_cart(user, cart)


@router.put("/items/{dish_id}")
def update_item(dish_id: RecordId, body: CartItemUpdate, user: Shopper, db: Database) -> CartOutput:
    return show_cart(user, carts.update_cart_item(db, user, dish_id, body.quantity))


@router.delete("")
def clear(user: Shopper, db: Database, forget_allergies: bool = False) -> CartOutput:
    return show_cart(user, carts.clear_cart(db, user, forget_allergies))
