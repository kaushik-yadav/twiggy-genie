from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from backend.models import Cart, Order, Restaurant, User, utc_now
from backend.services.carts import cart_eta, cart_total, find_cart_blocks
from backend.services.catalogue import DishView, RestaurantResult, SearchResult
from backend.services.orders import (
    SECOND_CONFIRMATION_ABOVE,
    PlaceResult,
    Preview,
    needs_second_confirmation,
)
from backend.services.policy import FoodLimits, combine_limits, find_label_gaps
from backend.services.simulator import CANCELLABLE_STAGES, TRACKING_NOTE, stage_at, stage_times

DISHES_PER_RESTAURANT = 5


class DishOutput(BaseModel):
    dish_id: str
    name: str
    price: int
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int
    eta_minutes: int
    rating: float
    can_order: bool
    blocked_reasons: list[str]


class RestaurantOutput(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    # Written by us from trusted fields, never copied from the restaurant's own text.
    summary: str
    rating: float
    price_band: int
    open_hours: str
    is_open: bool


class RestaurantMatch(RestaurantOutput):
    distance_km: float
    fastest_eta_minutes: int
    matching_dish_count: int
    top_dishes: list[DishOutput]


class AppliedLimits(BaseModel):
    city: str
    diets: list[str]
    allergens: list[str]
    warnings: list[str]
    # Shown for information. Search does not filter by it.
    usual_budget: int | None


class SearchOutput(BaseModel):
    applied_limits: AppliedLimits
    total_restaurants: int
    restaurants: list[RestaurantMatch]
    left_out: dict[str, int]
    closed_restaurants: list[str]
    ignored_words: list[str]
    similar_restaurant_names: list[str]
    cuisines_in_city: list[str]


class MenuOutput(BaseModel):
    restaurant: RestaurantOutput
    delivers_to_you: bool
    applied_diets: list[str]
    applied_allergens: list[str]
    warnings: list[str]
    dishes: list[DishOutput]


def show_dish(view: DishView) -> DishOutput:
    dish = view.dish
    return DishOutput(
        dish_id=dish.id,
        name=dish.name,
        price=dish.price,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        prep_minutes=dish.prep_minutes,
        eta_minutes=view.eta_minutes,
        rating=dish.rating,
        can_order=not view.blocks,
        blocked_reasons=[block.message for block in view.blocks],
    )


def restaurant_fields(restaurant: Restaurant) -> dict:
    """Fields that are safe to show. The restaurant's description is left out on purpose."""
    return {
        "restaurant_id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "summary": f"{restaurant.cuisine} restaurant in {restaurant.city}",
        "rating": restaurant.rating,
        "price_band": restaurant.price_band,
        "open_hours": restaurant.open_hours,
        "is_open": restaurant.is_open,
    }


def show_restaurant_match(result: RestaurantResult) -> RestaurantMatch:
    top_matches = result.matches[:DISHES_PER_RESTAURANT]
    return RestaurantMatch(
        **restaurant_fields(result.restaurant),
        distance_km=result.distance_km,
        fastest_eta_minutes=result.fastest_eta,
        matching_dish_count=len(result.matches),
        top_dishes=[show_dish(match) for match in top_matches],
    )


def show_search(user: User, result: SearchResult) -> SearchOutput:
    limits = AppliedLimits(
        city=user.address.city,
        diets=result.limits.diets,
        allergens=result.limits.allergens,
        warnings=find_label_gaps(result.limits),
        usual_budget=user.budget,
    )
    return SearchOutput(
        applied_limits=limits,
        total_restaurants=result.total_restaurants,
        restaurants=[show_restaurant_match(item) for item in result.restaurants],
        left_out=result.left_out,
        closed_restaurants=result.closed_restaurants,
        ignored_words=result.ignored_words,
        similar_restaurant_names=result.similar_restaurant_names,
        cuisines_in_city=result.cuisines_in_city,
    )


def show_menu(restaurant: Restaurant, views: list[DishView], limits: FoodLimits) -> MenuOutput:
    all_codes = {block.code for view in views for block in view.blocks}
    return MenuOutput(
        restaurant=RestaurantOutput(**restaurant_fields(restaurant)),
        delivers_to_you="OUT_OF_DELIVERY_AREA" not in all_codes,
        applied_diets=limits.diets,
        applied_allergens=limits.allergens,
        warnings=find_label_gaps(limits),
        dishes=[show_dish(view) for view in views],
    )


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class CartOutput(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartLine]
    total: int
    eta_minutes: int | None
    applied_diets: list[str]
    applied_allergens: list[str]
    warnings: list[str]
    # Filled when a profile change or a closure makes a dish in the cart unsafe to order.
    problems: list[str]


class PreviewOutput(BaseModel):
    confirmation_id: str
    expires_at: datetime
    cart: CartOutput
    delivery_address: str
    needs_second_confirmation: bool
    warnings: list[str]
    next_step: str


class StageOutput(BaseModel):
    stage: str
    at: datetime
    reached: bool


class OrderOutput(BaseModel):
    order_id: str
    status: Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
    restaurant_name: str
    items: list[CartLine]
    total: int
    eta_minutes: int
    delivery_address: str
    placed_at: datetime
    cancelled_at: datetime | None
    can_cancel: bool
    timeline: list[StageOutput]
    tracking_note: str


class PlaceOrderOutput(BaseModel):
    status: Literal["placed", "needs_second_confirmation"]
    message: str
    order: OrderOutput | None = None
    confirmation_id: str | None = None
    expires_at: datetime | None = None


def show_line(dish_id: str, name: str, quantity: int, unit_price: int) -> CartLine:
    return CartLine(
        dish_id=dish_id,
        name=name,
        quantity=quantity,
        unit_price=unit_price,
        line_total=unit_price * quantity,
    )


def show_cart(user: User, cart: Cart) -> CartOutput:
    has_items = len(cart.items) > 0
    can_deliver = has_items and cart.restaurant.city == user.address.city
    limits = combine_limits(user, cart)
    return CartOutput(
        restaurant_id=cart.restaurant.id if has_items else None,
        restaurant_name=cart.restaurant.name if has_items else None,
        items=[
            show_line(item.dish_id, item.dish.name, item.quantity, item.dish.price)
            for item in cart.items
        ],
        total=cart_total(cart),
        eta_minutes=cart_eta(cart, user) if can_deliver else None,
        applied_diets=limits.diets,
        applied_allergens=limits.allergens,
        warnings=find_label_gaps(limits),
        problems=[block.message for block in find_cart_blocks(cart, user)],
    )


def show_preview(user: User, preview: Preview) -> PreviewOutput:
    confirmation = preview.confirmation
    return PreviewOutput(
        confirmation_id=confirmation.id,
        expires_at=confirmation.expires_at,
        cart=show_cart(user, preview.cart),
        delivery_address=confirmation.delivery_address,
        needs_second_confirmation=needs_second_confirmation(confirmation.total),
        warnings=preview.warnings,
        next_step="Show this preview to the user. Call place_order only after they say yes.",
    )


def show_order(order: Order) -> OrderOutput:
    now = utc_now()
    status = stage_at(order.placed_at, order.cancelled_at, now)
    stopped_at = order.cancelled_at or now
    timeline = [
        StageOutput(stage=stage, at=time, reached=time <= stopped_at)
        for stage, time in stage_times(order.placed_at).items()
    ]
    return OrderOutput(
        order_id=order.id,
        status=status,
        restaurant_name=order.restaurant.name,
        items=[
            show_line(item.dish_id, item.name, item.quantity, item.unit_price)
            for item in order.items
        ],
        total=order.total,
        eta_minutes=order.eta_minutes,
        delivery_address=order.delivery_address,
        placed_at=order.placed_at,
        cancelled_at=order.cancelled_at,
        can_cancel=status in CANCELLABLE_STAGES,
        timeline=timeline,
        tracking_note=TRACKING_NOTE,
    )


def show_place_result(result: PlaceResult) -> PlaceOrderOutput:
    if result.order is not None:
        order = show_order(result.order)
        return PlaceOrderOutput(status="placed", message="Order placed.", order=order)
    second = result.second_confirmation
    return PlaceOrderOutput(
        status="needs_second_confirmation",
        message=(
            f"NOT ordered yet. The total is Rs {second.total}, above Rs "
            f"{SECOND_CONFIRMATION_ABOVE}. Ask the user again. If they say yes, call place_order "
            "with this new confirmation_id."
        ),
        confirmation_id=second.id,
        expires_at=second.expires_at,
    )
