from fastapi import APIRouter

from backend.api.dependencies import AccountOwner, Database, Shopper
from backend.schemas import AddToCartInput, CartItemUpdate, ChosenLimits, RecordId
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


@router.delete("/items")
def remove_all_items(user: Shopper, db: Database) -> CartOutput:
    """Unlike clearing the cart, this keeps every diet, allergy and price limit."""
    return show_cart(user, carts.remove_all_dishes(db, user))


# Only the web app may take back limits this way, not an assistant with a token.
@router.put("/limits")
def choose_limits(body: ChosenLimits, user: AccountOwner, db: Database) -> CartOutput:
    """The preferences beside the chat. Genie reads them again before every answer."""
    return show_cart(user, carts.choose_limits(db, user, body.model_dump(exclude_unset=True)))


@router.delete("/limits")
def forget_limits(user: AccountOwner, db: Database) -> CartOutput:
    """For a new chat: drop the diet and price limit named in the last one."""
    return show_cart(user, carts.start_new_chat(db, user))


@router.delete("")
def clear(user: Shopper, db: Database, forget_allergies: bool = False) -> CartOutput:
    return show_cart(user, carts.clear_cart(db, user, forget_allergies))
