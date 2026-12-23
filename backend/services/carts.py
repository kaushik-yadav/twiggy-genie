from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.errors import TwiggyError
from backend.geo import travel_minutes
from backend.models import Cart, CartItem, Dish, User
from backend.services.allergens import normalise_allergens
from backend.services.catalogue import distance_to_user, find_all_blocks
from backend.services.policy import Block, combine_limits, normalise_diet

MAX_QUANTITY = 50


def get_cart(db: Session, user: User, lock: bool = False) -> Cart:
    """Load the user's cart, creating it when missing. A lock makes other changes wait."""
    new_cart = insert(Cart).values(user_id=user.id, extra_diets=[], extra_allergens=[], version=0)
    db.execute(new_cart.on_conflict_do_nothing())
    statement = select(Cart).where(Cart.user_id == user.id)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return db.scalars(statement).one()


def add_limits(cart: Cart, diet: str | None, allergens: list[str]) -> None:
    """Add limits named in chat to a locked cart."""
    new_diets = [normalise_diet(diet)] if diet else []
    all_diets = sorted({*cart.extra_diets, *new_diets})
    all_allergens = sorted({*cart.extra_allergens, *normalise_allergens(allergens)})
    if all_diets != cart.extra_diets or all_allergens != cart.extra_allergens:
        cart.extra_diets = all_diets
        cart.extra_allergens = all_allergens
        # A new version makes older previews invalid.
        cart.version += 1


def cart_total(cart: Cart) -> int:
    return sum(item.dish.price * item.quantity for item in cart.items)


def cart_eta(cart: Cart, user: User) -> int:
    """Dishes cook side by side, so only the slowest one counts."""
    slowest_dish = max(item.dish.prep_minutes for item in cart.items)
    return slowest_dish + travel_minutes(distance_to_user(cart.restaurant, user.address))


def find_cart_blocks(cart: Cart, user: User) -> list[Block]:
    limits = combine_limits(user, cart)
    blocks = []
    for item in cart.items:
        blocks.extend(find_all_blocks(item.dish, user, limits))
    return blocks


def raise_first_block(blocks: list[Block]) -> None:
    if not blocks:
        return
    first = blocks[0]
    all_blocks = [vars(block) for block in blocks]
    raise TwiggyError(first.code, first.message, 409, {"problems": all_blocks})


def check_quantity(quantity: int) -> None:
    if quantity > MAX_QUANTITY:
        message = f"You can order at most {MAX_QUANTITY} of one dish."
        raise TwiggyError("QUANTITY_LIMIT", message)


def add_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int,
    diet: str | None = None,
    exclude_allergens: list[str] = (),
    replace_cart: bool = False,
) -> Cart:
    """Add a dish only after every safety check passes."""
    if quantity < 1:
        raise TwiggyError("INVALID_QUANTITY", "Quantity must be at least 1.")
    cart = get_cart(db, user, lock=True)
    if diet or exclude_allergens:
        add_limits(cart, diet, exclude_allergens)
        # Saved at once, so the limits survive even if the dish is refused.
        db.commit()
        cart = get_cart(db, user, lock=True)
        # Added again, because another request may have cleared the cart in between.
        add_limits(cart, diet, exclude_allergens)
    dish = db.get(Dish, dish_id.strip().upper())
    if dish is None:
        raise TwiggyError("DISH_NOT_FOUND", f"No dish has id {dish_id}.", 404)

    raise_first_block(find_all_blocks(dish, user, combine_limits(user, cart)))

    if cart.items and cart.restaurant_id != dish.restaurant_id:
        if not replace_cart:
            message = (
                f"Your cart has dishes from {cart.restaurant.name}. An order can only have one "
                "restaurant. Set replace_cart to true to start a new cart."
            )
            raise TwiggyError("DIFFERENT_RESTAURANT", message, 409)
        cart.items.clear()
        db.flush()

    existing = next((item for item in cart.items if item.dish_id == dish.id), None)
    if existing:
        check_quantity(existing.quantity + quantity)
        existing.quantity += quantity
    else:
        check_quantity(quantity)
        cart.items.append(CartItem(dish_id=dish.id, dish=dish, quantity=quantity))
    cart.restaurant = dish.restaurant
    cart.version += 1
    db.commit()
    return cart


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> Cart:
    """Set the quantity of a dish already in the cart. Zero removes it."""
    if quantity < 0:
        raise TwiggyError("INVALID_QUANTITY", "Quantity cannot be negative.")
    check_quantity(quantity)
    cart = get_cart(db, user, lock=True)
    wanted_id = dish_id.strip().upper()
    item = next((item for item in cart.items if item.dish_id == wanted_id), None)
    if item is None:
        raise TwiggyError("NOT_IN_CART", f"Dish {dish_id} is not in your cart.", 404)
    if quantity == 0:
        cart.items.remove(item)
    else:
        item.quantity = quantity
    cart.version += 1
    db.commit()
    return cart


def clear_cart(db: Session, user: User) -> Cart:
    cart = get_cart(db, user, lock=True)
    empty_cart(cart)
    db.commit()
    return cart


def empty_cart(cart: Cart) -> None:
    cart.items.clear()
    cart.restaurant = None
    cart.extra_diets = []
    cart.extra_allergens = []
    cart.version += 1
