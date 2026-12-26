from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from backend.geo import distance_km
from backend.models import Address, Cart, CartItem, Order, Restaurant, User, utc_now
from backend.services.carts import (
    cart_eta,
    cart_total,
    is_over_budget,
    list_cart_problems,
    list_cart_warnings,
)
from backend.services.catalogue import (
    DishView,
    RestaurantResult,
    SearchFilters,
    SearchResult,
    distance_to_user,
)
from backend.services.orders import (
    SECOND_CONFIRMATION_ABOVE,
    PlaceResult,
    Preview,
    needs_second_confirmation,
)
from backend.services.policy import FoodLimits, combine_limits, find_label_gaps
from backend.services.search_notes import write_search_note
from backend.services.simulator import CANCELLABLE_STAGES, describe_arrival, stage_at, stage_times

DISHES_PER_RESTAURANT = 5

# Shared field types. Their descriptions are sent to the assistant.
Rupees = Annotated[int, Field(description="In rupees")]
UtcTime = Annotated[datetime, Field(description="In UTC. India is 5 hours 30 minutes ahead")]
AppliedDiets = Annotated[
    list[str], Field(description="Every diet being enforced. 'nonveg' means no restriction")
]
AppliedAllergens = Annotated[
    list[str], Field(description="Every allergy being enforced, from the profile and the chat")
]
Warnings = Annotated[list[str], Field(description="Tell the user about each of these")]


class DishOutput(BaseModel):
    dish_id: str
    name: str
    price: Rupees
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(description="From 0 to 5. 4 or more is spicy")
    allergens: list[str] = Field(description="Allergens on the dish's label")
    prep_minutes: int
    eta_minutes: int = Field(description="Preparation plus travel to the user")
    rating: float
    can_order: bool = Field(description="False when add_to_cart would refuse this dish")
    blocked_reasons: list[str] = Field(description="Why this user cannot order the dish")


class RestaurantOutput(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    # Written by us from trusted fields, never copied from the restaurant's own text.
    summary: str
    rating: float
    price_band: int = Field(description="1 is cheapest")
    open_hours: str = Field(description="For information. is_open decides if orders are taken")
    is_open: bool


class RestaurantMatch(RestaurantOutput):
    distance_km: float
    fastest_eta_minutes: int
    matching_dish_count: int = Field(description="All matches. Use get_menu to see the rest")
    top_dishes: list[DishOutput] = Field(description="At most 5 of the matching dishes")


class AppliedLimits(BaseModel):
    city: str
    diets: AppliedDiets
    allergens: AppliedAllergens
    warnings: Warnings
    usual_budget: int | None = Field(description="In rupees. Search does not filter by it")


class SearchOutput(BaseModel):
    applied_limits: AppliedLimits
    total_restaurants: int = Field(description="All matches, before the limit is applied")
    restaurants: list[RestaurantMatch]
    fitting_dishes: int = Field(description="Results that fit, counting every size and restaurant")
    only_dish: str | None = Field(description="Set when every dish that fits is the same dish")
    unsafe_dishes: dict[str, int] = Field(
        description="Dishes that fit the search but not an allergy or the diet, each counted once"
    )
    note: str | None = Field(description="Parts of the query that had no effect, and what to do")
    left_out_dishes: dict[str, int] = Field(
        description="How many matching dishes were left out, for each reason"
    )
    closed_restaurants: list[str] = Field(description="Matching restaurants that are closed now")
    similar_restaurant_names: list[str] = Field(description="Close names, if nothing matched")
    cuisines_in_city: list[str]


class MenuOutput(BaseModel):
    restaurant: RestaurantOutput
    delivers_to_you: bool
    applied_diets: AppliedDiets
    applied_allergens: AppliedAllergens
    warnings: Warnings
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


def show_search(user: User, result: SearchResult, filters: SearchFilters) -> SearchOutput:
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
        fitting_dishes=result.fitting_dishes,
        only_dish=result.only_dish,
        unsafe_dishes=result.unsafe_dishes,
        note=write_search_note(result, filters),
        left_out_dishes=result.left_out_dishes,
        closed_restaurants=result.closed_restaurants,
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
    unit_price: Rupees
    line_total: Rupees


class CartDish(CartLine):
    spice_level: int = Field(description="From 0 to 5. 1 or less is mild")


class CartOutput(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartDish]
    total: Rupees
    eta_minutes: int | None
    distance_km: float | None
    applied_diets: AppliedDiets
    applied_allergens: AppliedAllergens
    max_total: int | None = Field(description="The price limit named in chat, in rupees")
    over_usual_budget: bool = Field(description="True when the total is above the usual budget")
    warnings: Warnings
    problems: list[str] = Field(description="Why this cart cannot be ordered. Empty when it can")


class PreviewOutput(BaseModel):
    confirmation_id: str = Field(description="Send to place_order after the user says yes")
    expires_at: UtcTime
    cart: CartOutput
    delivery_address: str
    needs_second_confirmation: bool = Field(description="The user will be asked twice")
    warnings: Warnings
    next_step: str


class StageOutput(BaseModel):
    stage: str
    at: UtcTime
    reached: bool


class OrderOutput(BaseModel):
    order_id: str
    status: Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
    restaurant_name: str
    items: list[CartLine]
    total: Rupees
    eta_minutes: int
    distance_km: float
    delivery_address: str
    placed_at: UtcTime
    cancelled_at: datetime | None
    can_cancel: bool
    timeline: list[StageOutput]
    tracking_note: str


class UsualOrder(BaseModel):
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]


class PlaceOrderOutput(BaseModel):
    status: Literal["placed", "needs_second_confirmation"] = Field(
        description="Only 'placed' means the order went through"
    )
    message: str
    order: OrderOutput | None = None
    confirmation_id: str | None = Field(
        default=None, description="A new id for the second confirmation"
    )
    expires_at: UtcTime | None = None


def show_line(dish_id: str, name: str, quantity: int, unit_price: int) -> CartLine:
    return CartLine(
        dish_id=dish_id,
        name=name,
        quantity=quantity,
        unit_price=unit_price,
        line_total=unit_price * quantity,
    )


def show_cart_dish(item: CartItem) -> CartDish:
    line = show_line(item.dish_id, item.dish.name, item.quantity, item.dish.price)
    return CartDish(**line.model_dump(), spice_level=item.dish.spice_level)


def measure_distance(restaurant: Restaurant, address: Address) -> float:
    return round(distance_to_user(restaurant, address), 1)


def show_cart(user: User, cart: Cart) -> CartOutput:
    has_items = len(cart.items) > 0
    can_deliver = has_items and cart.restaurant.city == user.address.city
    limits = combine_limits(user, cart)
    return CartOutput(
        restaurant_id=cart.restaurant.id if has_items else None,
        restaurant_name=cart.restaurant.name if has_items else None,
        items=[show_cart_dish(item) for item in cart.items],
        total=cart_total(cart),
        eta_minutes=cart_eta(cart, user) if can_deliver else None,
        distance_km=measure_distance(cart.restaurant, user.address) if can_deliver else None,
        applied_diets=limits.diets,
        applied_allergens=limits.allergens,
        max_total=cart.max_total,
        over_usual_budget=is_over_budget(user, cart),
        warnings=list_cart_warnings(user, cart),
        problems=list_cart_problems(user, cart),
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
        distance_km=round(
            distance_km(
                order.restaurant.lat, order.restaurant.lng, order.delivery_lat, order.delivery_lng
            ),
            1,
        ),
        delivery_address=order.delivery_address,
        placed_at=order.placed_at,
        cancelled_at=order.cancelled_at,
        can_cancel=status in CANCELLABLE_STAGES,
        timeline=timeline,
        tracking_note=describe_arrival(order.placed_at, order.cancelled_at, now),
    )


def show_usual_order(order: Order) -> UsualOrder:
    return UsualOrder(
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name,
        items=show_order(order).items,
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
