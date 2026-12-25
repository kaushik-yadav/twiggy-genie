from collections.abc import Callable
from dataclasses import dataclass

from mcp.types import ToolAnnotations
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.models import User
from backend.schemas import (
    AddToCartInput,
    CancelOrderInput,
    ClearCartInput,
    GetMenuInput,
    NoInput,
    PlaceOrderInput,
    PreviewInput,
    RemoveAllergyInput,
    SaveLimitsInput,
    SearchInput,
    TrackOrderInput,
    UpdateCartItemInput,
)
from backend.services import carts, catalogue, orders
from backend.views import (
    CartOutput,
    MenuOutput,
    OrderOutput,
    PlaceOrderOutput,
    PreviewOutput,
    SearchOutput,
    show_cart,
    show_menu,
    show_order,
    show_place_result,
    show_preview,
    show_search,
)

READS = ToolAnnotations(read_only_hint=True, open_world_hint=False)
# Not marked read-only, because limits named in chat are saved to the cart.
SAVES_LIMITS = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
CHANGES_CART = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
# Clients that respect this hint ask the user before running the tool.
ASK_USER_FIRST = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)


def search_restaurants(db: Session, user: User, body: SearchInput) -> SearchOutput:
    filters = catalogue.SearchFilters(**body.model_dump())
    return show_search(user, carts.search_and_save_limits(db, user, filters))


def get_menu(db: Session, user: User, body: GetMenuInput) -> MenuOutput:
    restaurant, views, limits = carts.get_menu_and_save_limits(db, user, **body.model_dump())
    return show_menu(restaurant, views, limits)


def add_to_cart(db: Session, user: User, body: AddToCartInput) -> CartOutput:
    return show_cart(user, carts.add_to_cart(db, user, **body.model_dump()))


def save_limits(db: Session, user: User, body: SaveLimitsInput) -> CartOutput:
    return show_cart(user, carts.set_limits(db, user, **body.model_dump()))


def remove_allergy(db: Session, user: User, body: RemoveAllergyInput) -> CartOutput:
    return show_cart(user, carts.remove_allergies(db, user, body.allergens))


def update_cart_item(db: Session, user: User, body: UpdateCartItemInput) -> CartOutput:
    return show_cart(user, carts.update_cart_item(db, user, body.dish_id, body.quantity))


def view_cart(db: Session, user: User, body: NoInput) -> CartOutput:
    return show_cart(user, carts.get_cart(db, user, lock=True))


def clear_cart(db: Session, user: User, body: ClearCartInput) -> CartOutput:
    return show_cart(user, carts.clear_cart(db, user, body.forget_allergies))


def preview_order(db: Session, user: User, body: PreviewInput) -> PreviewOutput:
    return show_preview(user, orders.preview_order(db, user, body.max_total))


def place_order(db: Session, user: User, body: PlaceOrderInput) -> PlaceOrderOutput:
    return show_place_result(orders.place_order(db, user, body.confirmation_id))


def track_order(db: Session, user: User, body: TrackOrderInput) -> OrderOutput:
    return show_order(orders.get_order(db, user, body.order_id))


def cancel_order(db: Session, user: User, body: CancelOrderInput) -> OrderOutput:
    return show_order(orders.cancel_order(db, user, body.order_id))


@dataclass(frozen=True)
class TwiggyTool:
    """An MCP tool: a typed input, a typed output, and the service call between them."""

    run: Callable[[Session, User, BaseModel], BaseModel]
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    annotations: ToolAnnotations
    description: str


TOOLS = {
    "search_restaurants": TwiggyTool(
        search_restaurants,
        SearchInput,
        SearchOutput,
        SAVES_LIMITS,
        "Find restaurants in the user's city with dishes they can safely eat. Put only a dish, "
        "cuisine or restaurant name in query, and use the filters for everything else: price, "
        "spice, delivery time and allergens. Use veg_only for one vegetarian dish or a mixed "
        "group, and diet only when it covers the whole order. A diet stays on until the order is "
        "placed, and allergies stay on until the user takes them back. If nothing is found, "
        "left_out_dishes says why.",
    ),
    "get_menu": TwiggyTool(
        get_menu,
        GetMenuInput,
        MenuOutput,
        SAVES_LIMITS,
        "Show every dish of one restaurant. Dishes with can_order false must not be offered; "
        "blocked_reasons explains why. diet and exclude_allergens stay on, as in a search.",
    ),
    "save_limits": TwiggyTool(
        save_limits,
        SaveLimitsInput,
        CartOutput,
        SAVES_LIMITS,
        "Save an allergy, a food that makes the user ill, a diet or a price limit for the whole "
        "order as soon as they name it, even when there is nothing to search for yet. Every later "
        "search, cart and preview then respects it. remove_diet drops a diet named in chat, and "
        "the cart stays.",
    ),
    "remove_allergy": TwiggyTool(
        remove_allergy,
        RemoveAllergyInput,
        CartOutput,
        ASK_USER_FIRST,
        "Stop avoiding an allergy the user named in chat. Call this only when they take it back, "
        "as in 'I am not lactose intolerant after all'. The cart and every other limit stay. An "
        "allergy saved in their account can only be changed there.",
    ),
    "add_to_cart": TwiggyTool(
        add_to_cart,
        AddToCartInput,
        CartOutput,
        CHANGES_CART,
        "Add a dish to the cart. Dishes that break the user's diet or allergies are refused. "
        "If the user named an allergy or diet in the chat, send it here too, and send it again "
        "if the call fails.",
    ),
    "update_cart_item": TwiggyTool(
        update_cart_item,
        UpdateCartItemInput,
        CartOutput,
        CHANGES_CART,
        "Set the quantity of a dish already in the cart, for example when the user says "
        "'make it two'. A quantity of 0 removes the dish.",
    ),
    "view_cart": TwiggyTool(
        view_cart,
        NoInput,
        CartOutput,
        READS,
        "Show the cart, its total and its delivery time.",
    ),
    "clear_cart": TwiggyTool(
        clear_cart,
        ClearCartInput,
        CartOutput,
        ASK_USER_FIRST,
        "Empty the cart and forget the diet and price limit named in chat. Call this only when "
        "the user asks to start over. Allergies stay on unless "
        "forget_allergies is true. Their saved profile always applies.",
    ),
    "preview_order": TwiggyTool(
        preview_order,
        PreviewInput,
        PreviewOutput,
        CHANGES_CART,
        "Check the cart and get a confirmation_id for it. Show the dishes, total and address to "
        "the user and ask if they want to order. If they named a price limit, send it as "
        "max_total; it stays on for later previews. This does not place the order.",
    ),
    "place_order": TwiggyTool(
        place_order,
        PlaceOrderInput,
        PlaceOrderOutput,
        ASK_USER_FIRST,
        "Place the order. Call this only after the user has seen the preview and said yes to it, "
        "with the confirmation_id from that preview. If the status is needs_second_confirmation, "
        "nothing was ordered: ask the user again before using the new confirmation_id.",
    ),
    "track_order": TwiggyTool(
        track_order,
        TrackOrderInput,
        OrderOutput,
        READS,
        "Show the status of an order. Leave order_id out for the latest one.",
    ),
    "cancel_order": TwiggyTool(
        cancel_order,
        CancelOrderInput,
        OrderOutput,
        ASK_USER_FIRST,
        "Cancel an order that the kitchen has not started. Call this only when the user asks.",
    ),
}
