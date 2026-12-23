from typing import Literal

from pydantic import BaseModel

from backend.models import Restaurant, User
from backend.services.catalogue import DishView, RestaurantResult, SearchFilters, SearchResult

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
    diet: str
    allergens: list[str]
    default_budget: int | None


class SearchOutput(BaseModel):
    applied_limits: AppliedLimits
    total_restaurants: int
    restaurants: list[RestaurantMatch]
    blocked_matches: dict[str, int]
    closed_restaurants: list[str]
    similar_restaurant_names: list[str]


class MenuOutput(BaseModel):
    restaurant: RestaurantOutput
    delivers_to_you: bool
    dishes: list[DishOutput]


def show_dish(view: DishView, restaurant_available: bool = True) -> DishOutput:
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
        can_order=restaurant_available and not view.blocks,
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
    is_open = result.restaurant.is_open
    top_matches = result.matches[:DISHES_PER_RESTAURANT]
    return RestaurantMatch(
        **restaurant_fields(result.restaurant),
        distance_km=result.distance_km,
        fastest_eta_minutes=result.fastest_eta,
        matching_dish_count=len(result.matches),
        top_dishes=[show_dish(match, is_open) for match in top_matches],
    )


def show_search(user: User, filters: SearchFilters, result: SearchResult) -> SearchOutput:
    limits = AppliedLimits(
        city=user.address.city,
        diet=user.diet,
        allergens=sorted({*user.allergens, *filters.exclude_allergens}),
        default_budget=user.budget,
    )
    return SearchOutput(
        applied_limits=limits,
        total_restaurants=result.total_restaurants,
        restaurants=[show_restaurant_match(item) for item in result.restaurants],
        blocked_matches=result.blocked_matches,
        closed_restaurants=result.closed_restaurants,
        similar_restaurant_names=result.similar_restaurant_names,
    )


def show_menu(user: User, restaurant: Restaurant, views: list[DishView]) -> MenuOutput:
    delivers = restaurant.city == user.address.city
    available = delivers and restaurant.is_open
    return MenuOutput(
        restaurant=RestaurantOutput(**restaurant_fields(restaurant)),
        delivers_to_you=delivers,
        dishes=[show_dish(view, available) for view in views],
    )
