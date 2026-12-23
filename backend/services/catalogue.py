import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager

from backend.errors import TwiggyError
from backend.geo import distance_km, travel_minutes
from backend.models import Address, Dish, Restaurant, User
from backend.services.policy import Block, find_blocks

FILLER_WORDS = {"food", "dish", "meal", "some", "a", "an", "the", "for", "me", "with", "and"}
SIMILAR_NAME_SCORE = 0.6


@dataclass
class SearchFilters:
    query: str | None = None
    cuisine: str | None = None
    veg_only: bool = False
    max_price: int | None = None
    min_rating: float | None = None
    max_eta_minutes: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    exclude_allergens: list[str] = field(default_factory=list)
    include_closed: bool = False
    sort_by: str = "rating"
    limit: int = 10


@dataclass
class DishView:
    """A dish as one user sees it: delivery time, and why it may be blocked."""

    dish: Dish
    eta_minutes: int
    blocks: list[Block]


@dataclass
class RestaurantResult:
    restaurant: Restaurant
    distance_km: float
    matches: list[DishView]

    @property
    def fastest_eta(self) -> int:
        return min(match.eta_minutes for match in self.matches)

    @property
    def lowest_price(self) -> int:
        return min(match.dish.price for match in self.matches)


@dataclass
class SearchResult:
    restaurants: list[RestaurantResult]
    total_restaurants: int
    # Counts of matching dishes this user cannot order, grouped by reason.
    blocked_matches: dict[str, int]
    closed_restaurants: list[str]
    similar_restaurant_names: list[str]


def split_words(text: str) -> list[str]:
    """Lower-case words without plural endings or filler words."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    singular = [word[:-1] if len(word) > 3 and word.endswith("s") else word for word in words]
    return [word for word in singular if word not in FILLER_WORDS]


def has_all_words(text: str, wanted: list[str]) -> bool:
    available = split_words(text)
    return all(word in available for word in wanted)


def match_query(dishes: list[Dish], query: str) -> list[Dish]:
    """Match dish names first, then cuisine, then restaurant name.

    The order matters: 'Biryani Hub 96' is a seafood restaurant, so its name proves nothing.
    """
    wanted = split_words(query)
    if not wanted:
        return dishes
    text_sources = (
        lambda dish: dish.name,
        lambda dish: dish.restaurant.cuisine,
        lambda dish: dish.restaurant.name,
    )
    for get_text in text_sources:
        matches = [dish for dish in dishes if has_all_words(get_text(dish), wanted)]
        if matches:
            return matches
    return []


def find_similar_names(restaurant_names: list[str], query: str) -> list[str]:
    """Suggest restaurants whose name looks like the query or shares its number."""
    query_numbers = re.findall(r"\d+", query)
    scored = []
    for name in restaurant_names:
        score = SequenceMatcher(None, name.lower(), query.lower()).ratio()
        shares_number = name.split()[-1] in query_numbers
        if shares_number:
            score += 1
        if score >= SIMILAR_NAME_SCORE:
            scored.append((score, name))
    scored.sort(reverse=True)
    return [name for _, name in scored[:3]]


def distance_to_user(restaurant: Restaurant, address: Address) -> float:
    return distance_km(restaurant.lat, restaurant.lng, address.lat, address.lng)


def view_dish(dish: Dish, user: User, allergens: list[str]) -> DishView:
    kilometres = distance_to_user(dish.restaurant, user.address)
    eta = dish.prep_minutes + travel_minutes(kilometres)
    return DishView(dish, eta, find_blocks(dish, user.diet, allergens))


def load_city_dishes(db: Session, city: str, filters: SearchFilters) -> list[Dish]:
    """Apply the filters that the database can check."""
    statement = (
        select(Dish)
        .join(Dish.restaurant)
        .options(contains_eager(Dish.restaurant))
        .where(Restaurant.city == city)
    )
    if filters.cuisine:
        cuisine = filters.cuisine.strip().lower()
        statement = statement.where(func.lower(Restaurant.cuisine) == cuisine)
    if filters.min_rating is not None:
        statement = statement.where(Restaurant.rating >= filters.min_rating)
    if filters.veg_only:
        statement = statement.where(Dish.veg_type == "veg")
    if filters.max_price is not None:
        statement = statement.where(Dish.price <= filters.max_price)
    if filters.min_spice is not None:
        statement = statement.where(Dish.spice_level >= filters.min_spice)
    if filters.max_spice is not None:
        statement = statement.where(Dish.spice_level <= filters.max_spice)
    return list(db.scalars(statement.order_by(Dish.id)))


def group_by_restaurant(views: list[DishView], address: Address) -> list[RestaurantResult]:
    groups: dict[str, RestaurantResult] = {}
    for view in views:
        restaurant = view.dish.restaurant
        if restaurant.id not in groups:
            kilometres = distance_to_user(restaurant, address)
            groups[restaurant.id] = RestaurantResult(restaurant, round(kilometres, 1), [])
        groups[restaurant.id].matches.append(view)
    return list(groups.values())


def sort_restaurants(results: list[RestaurantResult], sort_by: str) -> None:
    sort_keys = {
        "rating": lambda result: (-result.restaurant.rating, result.fastest_eta),
        "eta": lambda result: (result.fastest_eta, -result.restaurant.rating),
        "price": lambda result: (result.lowest_price, -result.restaurant.rating),
    }
    results.sort(key=sort_keys[sort_by])
    for result in results:
        result.matches.sort(key=lambda view: (-view.dish.rating, view.dish.price))


def count_blocked(views: list[DishView]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for view in views:
        for code in {block.code for block in view.blocks}:
            counts[code] = counts.get(code, 0) + 1
    return counts


def search_restaurants(db: Session, user: User, filters: SearchFilters) -> SearchResult:
    """Find restaurants in the user's city with dishes this user can safely order."""
    dishes = load_city_dishes(db, user.address.city, filters)
    if filters.query:
        dishes = match_query(dishes, filters.query)

    allergens = sorted({*user.allergens, *filters.exclude_allergens})
    views = [view_dish(dish, user, allergens) for dish in dishes]
    if filters.max_eta_minutes is not None:
        views = [view for view in views if view.eta_minutes <= filters.max_eta_minutes]

    closed_names = {view.dish.restaurant.name for view in views if not view.dish.restaurant.is_open}
    if not filters.include_closed:
        views = [view for view in views if view.dish.restaurant.is_open]

    allowed_views = [view for view in views if not view.blocks]
    results = group_by_restaurant(allowed_views, user.address)
    sort_restaurants(results, filters.sort_by)

    similar_names = []
    if filters.query and not dishes:
        statement = select(Restaurant.name).where(Restaurant.city == user.address.city)
        similar_names = find_similar_names(list(db.scalars(statement)), filters.query)

    return SearchResult(
        restaurants=results[: filters.limit],
        total_restaurants=len(results),
        blocked_matches=count_blocked(views),
        closed_restaurants=sorted(closed_names),
        similar_restaurant_names=similar_names,
    )


def get_menu(
    db: Session, user: User, restaurant_id: str, exclude_allergens: list[str]
) -> tuple[Restaurant, list[DishView]]:
    """Return the full menu, with dishes this user can order first."""
    restaurant = db.get(Restaurant, restaurant_id.strip().upper())
    if restaurant is None:
        raise TwiggyError("RESTAURANT_NOT_FOUND", f"No restaurant has id {restaurant_id}.", 404)
    allergens = sorted({*user.allergens, *exclude_allergens})
    views = [view_dish(dish, user, allergens) for dish in restaurant.dishes]
    views.sort(key=lambda view: (len(view.blocks) > 0, view.dish.id))
    return restaurant, views
