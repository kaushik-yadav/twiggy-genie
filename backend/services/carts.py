import re

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload

from backend.database import read_only
from backend.errors import TwiggyError
from backend.geo import travel_minutes
from backend.models import Cart, CartItem, Confirmation, Dish, Restaurant, User
from backend.services.accounts import DEMO_EMAILS
from backend.services.allergens import normalise_allergens, read_taken_back, read_typo
from backend.services.catalogue import (
    DishView,
    SearchFilters,
    SearchResult,
    distance_to_user,
    find_all_blocks,
    get_menu,
    search_restaurants,
    tidy_query,
)
from backend.services.policy import (
    Block,
    FoodLimits,
    combine_limits,
    find_label_gaps,
    normalise_diet,
)

WITH_DISHES = joinedload(Cart.items).joinedload(CartItem.dish).joinedload(Dish.restaurant)
MAX_QUANTITY = 50
MAX_CHAT_ALLERGENS = 50


def get_cart(db: Session, user: User, lock: bool = False) -> Cart:
    """Load the user's cart, creating it when missing. A lock makes other changes wait."""
    find = lock_cart if lock else read_cart
    cart = find(db, user.id)
    if cart is None:
        values = {"user_id": user.id, "extra_diets": [], "extra_allergens": [], "version": 0}
        db.execute(insert(Cart).values(**values).on_conflict_do_nothing())
        db.commit()
        cart = find(db, user.id)
    return cart


def read_cart(db: Session, user_id: str) -> Cart | None:
    """The cart with its dishes, or the one this session has read already."""
    return db.get(Cart, user_id, options=[WITH_DISHES])


def lock_cart(db: Session, user_id: str) -> Cart | None:
    """The dishes are read again when they changed while we waited for the lock."""
    known = db.identity_map.get(db.identity_key(Cart, user_id))
    known_version = known.version if known else None
    statement = select(Cart).where(Cart.user_id == user_id).with_for_update()
    cart = db.scalar(statement.execution_options(populate_existing=True))
    # Every change of the dishes makes a new version.
    if cart is None or cart.version == known_version:
        return cart
    return db.get(Cart, user_id, options=[WITH_DISHES], populate_existing=True)


def read_shopper(db: Session, user_id: str) -> User | None:
    """The user, the address and the cart in one trip, for a session that has read nothing yet."""
    read_only(db)
    with_cart = joinedload(User.cart).options(WITH_DISHES)
    user = db.get(User, user_id, options=[joinedload(User.address), with_cart])
    # A change after this starts a transaction of its own.
    db.commit()
    return user


def save_price_limit(db: Session, user: User, max_total: int) -> None:
    """Remember a price limit, and cancel any preview made before it was named."""
    get_cart(db, user, lock=True).max_total = max_total
    cancel_unused_confirmations(db, user)
    db.commit()


def cancel_unused_confirmations(db: Session, user: User) -> None:
    db.execute(
        delete(Confirmation).where(Confirmation.user_id == user.id, Confirmation.used_at.is_(None))
    )


def add_limits(cart: Cart, diets: list[str], allergens: list[str]) -> None:
    """Add limits named in chat to a locked cart."""
    new_diets = [normalise_diet(diet) for diet in diets]
    all_diets = sorted({*cart.extra_diets, *new_diets})
    all_allergens = sorted({*cart.extra_allergens, *normalise_allergens(allergens)})
    if len(all_allergens) > MAX_CHAT_ALLERGENS:
        message = "Too many allergies were named in chat. Call clear_cart to start over."
        raise TwiggyError("TOO_MANY_ALLERGENS", message)
    if all_diets != cart.extra_diets or all_allergens != cart.extra_allergens:
        cart.extra_diets = all_diets
        cart.extra_allergens = all_allergens
        # A new version makes older previews invalid.
        cart.version += 1


def save_limits(db: Session, user: User, diets: list[str], allergens: list[str]) -> None:
    """Remember limits named in chat, so every later step enforces them."""
    if diets or allergens:
        cart = db.get(Cart, user.id)
        if cart and has_limits(cart, diets, allergens):
            return
        add_limits(get_cart(db, user, lock=True), diets, allergens)
        db.commit()


def has_limits(cart: Cart, diets: list[str], allergens: list[str]) -> bool:
    """True when the cart keeps to all of these already, so there is nothing to save."""
    new_diets = {normalise_diet(diet) for diet in diets} - {*cart.extra_diets}
    return not new_diets and not {*normalise_allergens(allergens)} - {*cart.extra_allergens}


def set_limits(
    db: Session,
    user: User,
    diet: str | None,
    exclude_allergens: list[str],
    max_total: int | None,
    remove_price_limit: bool,
    remove_diet: bool = False,
) -> Cart:
    """Save what the user named in chat before any search, or drop a diet or price limit."""
    cart = get_cart(db, user, lock=True)
    if remove_diet:
        drop_diet(user, cart)
    add_limits(cart, [diet] if diet else [], exclude_allergens)
    if max_total is not None or remove_price_limit:
        cart.max_total = max_total
        cart.searched_price = None
        cancel_unused_confirmations(db, user)
    db.commit()
    return cart


def choose_limits(
    db: Session, user: User, changes: dict[str, str | list[str] | int | None]
) -> Cart:
    """Replace what was named in chat, only where the user chose. Account limits always stay."""
    cart = get_cart(db, user, lock=True)
    if "diet" in changes:
        cart.extra_diets = [normalise_diet(changes["diet"])] if changes["diet"] else []
    if "allergens" in changes:
        cart.extra_allergens = sorted(normalise_allergens(changes["allergens"]))
    if "max_total" in changes:
        cart.max_total = changes["max_total"]
        cart.searched_price = None
    # A new version makes older previews invalid.
    cart.version += 1
    db.commit()
    return cart


def drop_diet(user: User, cart: Cart) -> None:
    """Only a diet named in chat can be dropped here. The one in the account always stays."""
    if not cart.extra_diets and user.diet != "nonveg":
        message = f"The {user.diet} diet is saved in the user's account, so only they can change "
        raise TwiggyError("SAVED_IN_ACCOUNT", message + "it, in Account. It still applies.", 409)
    cart.extra_diets = []
    # A new version makes older previews invalid.
    cart.version += 1


def start_new_chat(db: Session, user: User) -> Cart:
    """A diet or price limit was for the last chat. Dishes and allergies stay."""
    cart = get_cart(db, user, lock=True)
    if cart.extra_diets or cart.max_total or cart.searched_price:
        cart.extra_diets = []
        cart.max_total = None
        cart.searched_price = None
        cart.version += 1
    db.commit()
    return cart


def describes_the_user(result: SearchResult, filters: SearchFilters) -> bool:
    """'Veg biryani' describes one dish, but 'vegetarian' or 'veg food' describes the user."""
    says_vegetarian = re.search(r"(?<!non)(?<!non[\s-])vegetarian", tidy_query(filters.query))
    names_a_dish = result.meaning.menu_words or result.meaning.unknown_words
    return bool(says_vegetarian or not names_a_dish)


def search_and_save_limits(db: Session, user: User, filters: SearchFilters) -> SearchResult:
    """Search, then keep the limits found in the filters and in the search text."""
    cart = get_cart(db, user)
    result = search_restaurants(db, user, filters)
    diets = [
        diet
        for diet in result.meaning.diets
        if diet != "veg" or describes_the_user(result, filters)
    ]
    if filters.diet:
        diets.append(filters.diet)
    save_limits(db, user, diets, filters.exclude_allergens + result.avoided_foods)
    if filters.max_price is not None and cart.searched_price != filters.max_price:
        cart.searched_price = filters.max_price
        db.commit()
    return result


def get_menu_and_save_limits(
    db: Session, user: User, restaurant_id: str, diet: str | None, exclude_allergens: list[str]
) -> tuple[Restaurant, list[DishView], FoodLimits]:
    save_limits(db, user, [diet] if diet else [], exclude_allergens)
    return get_menu(db, user, restaurant_id, diet, exclude_allergens)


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


def is_over_budget(user: User, cart: Cart) -> bool:
    return user.budget is not None and cart_total(cart) > user.budget


def list_cart_warnings(user: User, cart: Cart) -> list[str]:
    """Things the user should hear before ordering. They never block the order."""
    total = cart_total(cart)
    warnings = []
    if is_over_budget(user, cart):
        warnings.append(f"The total of Rs {total} is above your usual budget of Rs {user.budget}.")
    # A limit for the whole order is enforced by the preview, so it needs no guess here.
    if cart.max_total is None and cart.searched_price and total > cart.searched_price:
        warnings.append(
            f"The total of Rs {total} is above the Rs {cart.searched_price} limit used in the "
            "search. Please check if that limit was for the whole order."
        )
    return warnings + find_label_gaps(combine_limits(user, cart))


def list_cart_problems(user: User, cart: Cart) -> list[str]:
    """Everything that would make the preview refuse this cart."""
    if not cart.items:
        return ["The cart is empty."]
    problems = [block.message for block in find_cart_blocks(cart, user)]
    total = cart_total(cart)
    if cart.max_total is not None and total > cart.max_total:
        problems.append(f"The total of Rs {total} is above the limit of Rs {cart.max_total}.")
    return problems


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
    restaurant_id: str | None = None,
) -> Cart:
    """Add a dish only after every safety check passes."""
    if quantity < 1:
        raise TwiggyError("INVALID_QUANTITY", "Quantity must be at least 1.")
    check_quantity(quantity)
    if restaurant_id is not None:
        check_restaurant(find_dish(db, dish_id), restaurant_id)
    cart = get_cart(db, user, lock=True)
    add_limits(cart, [diet] if diet else [], exclude_allergens)
    try:
        put_dish_in_cart(db, user, cart, dish_id, quantity, replace_cart)
    except TwiggyError:
        # The dish is refused, but the limits named with it must stay.
        db.commit()
        raise
    db.commit()
    return cart


def find_dish(db: Session, dish_id: str) -> Dish:
    dish = db.get(Dish, dish_id.strip().upper())
    if dish is None:
        raise TwiggyError("DISH_NOT_FOUND", f"No dish has id {dish_id}. Search for it first.", 404)
    return dish


def check_restaurant(dish: Dish, restaurant_id: str) -> None:
    """A dish id is enough. A restaurant sent with it must be the right one."""
    if dish.restaurant_id != restaurant_id.strip().upper():
        message = f"Dish {dish.id} is from restaurant {dish.restaurant_id}, not {restaurant_id}."
        raise TwiggyError("WRONG_RESTAURANT", message, 409)


def put_dish_in_cart(
    db: Session, user: User, cart: Cart, dish_id: str, quantity: int, replace_cart: bool
) -> None:
    """Change a locked cart. Every check comes before the first change."""
    dish = find_dish(db, dish_id)
    raise_first_block(find_all_blocks(dish, user, combine_limits(user, cart)))

    if cart.items and cart.restaurant_id != dish.restaurant_id:
        if not replace_cart:
            message = (
                f"Your cart has dishes from {cart.restaurant.name}. An order can only have one "
                "restaurant. If the user agrees to lose those dishes, set replace_cart to true."
            )
            raise TwiggyError("DIFFERENT_RESTAURANT", message, 409)
        cart.items.clear()
        db.flush()

    existing = next((item for item in cart.items if item.dish_id == dish.id), None)
    if existing:
        check_quantity(existing.quantity + quantity)
        existing.quantity += quantity
    else:
        cart.items.append(CartItem(dish_id=dish.id, dish=dish, quantity=quantity))
    cart.restaurant = dish.restaurant
    cart.version += 1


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
        if quantity > item.quantity:
            raise_first_block(find_all_blocks(item.dish, user, combine_limits(user, cart)))
        item.quantity = quantity
    cart.version += 1
    db.commit()
    return cart


def remove_all_dishes(db: Session, user: User) -> Cart:
    """Empty the cart but keep every limit, so a diet named in chat is never lost by a button."""
    cart = get_cart(db, user, lock=True)
    cart.items.clear()
    cart.version += 1
    db.commit()
    return cart


def clear_cart(db: Session, user: User, forget_allergies: bool = False) -> Cart:
    """Start over. Allergies named in chat stay on unless the user takes them back."""
    cart = get_cart(db, user, lock=True)
    empty_cart(cart)
    if forget_allergies:
        cart.extra_allergens = []
    db.commit()
    return cart


def remove_allergies(db: Session, user: User, allergens: list[str]) -> Cart:
    """Take back allergies named in chat. The ones saved in the account always stay."""
    cart = get_cart(db, user, lock=True)
    named = read_taken_back(allergens, cart.extra_allergens)
    if named is None:
        message = f"This is not clear. Send one of these names: {cart.extra_allergens}."
        raise TwiggyError("NOT_CLEAR", message)
    named = set(named)
    if named & set(user.allergens):
        message = "This allergy is saved in the user's account, so only they can remove it, in "
        raise TwiggyError("SAVED_IN_ACCOUNT", message + "Account. It is still avoided.", 409)
    if not named & set(cart.extra_allergens):
        message = f"This is not avoided in this chat. Avoided now: {cart.extra_allergens}."
        raise TwiggyError("NOT_AVOIDED", message, 404)
    # 'pinuts' goes together with the peanut it was read as.
    named |= {name for name in cart.extra_allergens if set(read_typo(name)) & named}
    cart.extra_allergens = [name for name in cart.extra_allergens if name not in named]
    # A new version makes older previews invalid.
    cart.version += 1
    db.commit()
    return cart


def reset_demo_cart(db: Session, user: User) -> None:
    """Stop one visitor's cart and allergies from reaching the next one on a shared account."""
    if user.email in DEMO_EMAILS:
        clear_cart(db, user, forget_allergies=True)


def empty_cart(cart: Cart) -> None:
    """Reset everything except allergies, because forgetting one is dangerous."""
    cart.items.clear()
    cart.restaurant = None
    cart.extra_diets = []
    cart.max_total = None
    cart.searched_price = None
    cart.version += 1
