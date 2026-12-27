import math
import re
import time
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager

from backend.errors import TwiggyError
from backend.geo import distance_km, travel_minutes
from backend.models import Address, Cart, Dish, Restaurant, User
from backend.services.allergens import (
    WORDS_BY_ALLERGEN,
    find_missed_allergies,
    is_named_as_allergy,
    normalise_allergens,
)
from backend.services.policy import Block, FoodLimits, combine_limits, find_food_blocks
from backend.services.search_words import (
    DESCRIPTIVE_WORDS,
    QueryMeaning,
    find_similar_names,
    menu_vocabulary,
    names_restaurant,
    read_query,
)
from backend.services.unwanted import drop_harmless_negatives, keep_foods, leave_out_restaurants
from backend.services.words import split_words

# Words about how many people or portions. They are never part of a dish name.
SERVING_WORDS = set(
    "one two three four five six seven eight nine ten eleven twelve dozen couple half full plate "
    "plates portion portions serving servings office team party family kid kids guest guests "
    "everyone friend friends bhai medium".split()
)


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
    diet: str | None = None
    exclude_allergens: list[str] = field(default_factory=list)
    include_closed: bool = False
    sort_by: str = "best"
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
    limits: FoodLimits
    # All dishes that fit, and their one name when they are all the same dish.
    fitting_dishes: int
    only_dish: str | None
    # Dishes that fit everything asked for, except an allergy or the diet. Each counts once.
    unsafe_dishes: dict[str, int]
    # How many dishes matched the query but were left out, for each reason.
    left_out_dishes: dict[str, int]
    closed_restaurants: list[str]
    # What the search text was understood to mean.
    meaning: QueryMeaning
    # Foods to avoid from the search text, without words that could never block a dish.
    avoided_foods: list[str]
    # Words in the search text that had no effect.
    ignored_words: list[str]
    # Ignored words that may name a dish we do not have.
    unmatched_words: list[str]
    similar_restaurant_names: list[str]
    cuisines_in_city: list[str]


def distance_to_user(restaurant: Restaurant, address: Address) -> float:
    return distance_km(restaurant.lat, restaurant.lng, address.lat, address.lng)


def find_restaurant_blocks(dish: Dish, user: User) -> list[Block]:
    """Reasons the restaurant cannot take this order, whatever the dish is."""
    restaurant = dish.restaurant
    blocks = []
    if restaurant.city != user.address.city:
        message = f"{restaurant.name} is in {restaurant.city} and cannot deliver to your address."
        blocks.append(Block(dish.id, "OUT_OF_DELIVERY_AREA", message))
    if not restaurant.is_open:
        message = f"{restaurant.name} is closed and not taking orders."
        blocks.append(Block(dish.id, "RESTAURANT_CLOSED", message))
    return blocks


def find_all_blocks(dish: Dish, user: User, limits: FoodLimits) -> list[Block]:
    """The single safety check used by search, menus, the cart, previews and orders."""
    return find_restaurant_blocks(dish, user) + find_food_blocks(dish, limits)


def view_dish(dish: Dish, user: User, limits: FoodLimits) -> DishView:
    kilometres = distance_to_user(dish.restaurant, user.address)
    eta = dish.prep_minutes + travel_minutes(kilometres)
    return DishView(dish, eta, find_all_blocks(dish, user, limits))


# Only for searching. The cart, the preview and the order always read the database again.
CATALOGUE_SECONDS = 600
city_dishes: dict[str, tuple[float, list[Dish]]] = {}


def load_city_dishes(db: Session, city: str) -> list[Dish]:
    """Every dish in a city. Kept for ten minutes, or each search would download them all."""
    loaded_at, dishes = city_dishes.get(city, (-math.inf, []))
    if time.monotonic() - loaded_at < CATALOGUE_SECONDS:
        return dishes
    # A session of its own, so nothing the request does later can change these dishes.
    with Session(db.get_bind(), expire_on_commit=False) as own_session:
        dishes = read_city_dishes(own_session, city)
    city_dishes[city] = (time.monotonic(), dishes)
    return dishes


def read_city_dishes(db: Session, city: str) -> list[Dish]:
    statement = (
        select(Dish)
        .join(Dish.restaurant)
        .options(contains_eager(Dish.restaurant).defer(Restaurant.description))
        .where(Restaurant.city == city)
        .order_by(Dish.id)
    )
    return list(db.scalars(statement))


def list_cuisines(db: Session, city: str) -> list[str]:
    """Every cuisine that can be ordered in a city now."""
    dishes = load_city_dishes(db, city)
    return sorted({dish.restaurant.cuisine for dish in dishes if dish.restaurant.is_open})


def has_all_words(text: str, wanted: list[str]) -> bool:
    """True when every wanted word appears. Wanting nothing matches nothing."""
    available = split_words(text)
    return bool(wanted) and all(word in available for word in wanted)


def is_cuisine(restaurant: Restaurant, cuisine: str) -> bool:
    if restaurant.cuisine.lower() == cuisine.strip().lower():
        return True
    wanted = [word for word in split_words(cuisine) if word not in DESCRIPTIVE_WORDS]
    return has_all_words(restaurant.cuisine, wanted)


def match_either(dishes: list[Dish], query: str) -> list[Dish]:
    """'Idli or dosa' finds both, because no dish has both names."""
    parts = re.split(r"\b(?:or|ya)\b|या|/", query.lower())
    if len(parts) < 2:
        return []
    vocabulary = menu_vocabulary(dishes)
    wanted = [read_query(part, vocabulary).menu_words for part in parts]
    return [dish for dish in dishes if any(has_all_words(dish.name, words) for words in wanted)]


def match_query(dishes: list[Dish], query: str, meaning: QueryMeaning) -> list[Dish]:
    """Return the dishes a query names.

    A restaurant only matches by its full name: 'Biryani Hub 96' sells seafood, not biryani.
    """
    from_restaurant = [dish for dish in dishes if names_restaurant(query, dish.restaurant)]
    if from_restaurant:
        name_words = split_words(from_restaurant[0].restaurant.name)
        dish_words = [word for word in meaning.menu_words if word not in name_words]
        narrowed = [dish for dish in from_restaurant if has_all_words(dish.name, dish_words)]
        return narrowed or from_restaurant
    if meaning.menu_words:
        by_name = [dish for dish in dishes if has_all_words(dish.name, meaning.menu_words)]
        by_cuisine = [
            dish for dish in dishes if has_all_words(dish.restaurant.cuisine, meaning.menu_words)
        ]
        return by_name or by_cuisine or match_either(dishes, query)
    if meaning.is_empty or meaning.unknown_words:
        return []
    return dishes


def reasons_to_leave_out(view: DishView, filters: SearchFilters) -> list[str]:
    """Check one dish against every filter and safety rule."""
    dish = view.dish
    restaurant = dish.restaurant
    if filters.cuisine and not is_cuisine(restaurant, filters.cuisine):
        # The only reason that matters, so the other counts describe the wanted cuisine.
        return ["other_cuisine"]
    reasons = []
    for block in view.blocks:
        is_wanted_anyway = block.code == "RESTAURANT_CLOSED" and filters.include_closed
        if not is_wanted_anyway:
            reasons.append(block.code.lower())
    if filters.veg_only and dish.veg_type != "veg":
        reasons.append("not_veg")
    if filters.max_price is not None and dish.price > filters.max_price:
        reasons.append("over_max_price")
    if filters.min_rating is not None and restaurant.rating < filters.min_rating:
        reasons.append("below_min_rating")
    if filters.max_eta_minutes is not None and view.eta_minutes > filters.max_eta_minutes:
        reasons.append("over_max_eta")
    if filters.min_spice is not None and dish.spice_level < filters.min_spice:
        reasons.append("below_min_spice")
    if filters.max_spice is not None and dish.spice_level > filters.max_spice:
        reasons.append("above_max_spice")
    return reasons


def group_by_restaurant(views: list[DishView], address: Address) -> list[RestaurantResult]:
    groups: dict[str, RestaurantResult] = {}
    for view in views:
        restaurant = view.dish.restaurant
        if restaurant.id not in groups:
            kilometres = distance_to_user(restaurant, address)
            groups[restaurant.id] = RestaurantResult(restaurant, round(kilometres, 1), [])
        groups[restaurant.id].matches.append(view)
    return list(groups.values())


def score(view: DishView) -> float:
    """Stars, minus one for every 30 minutes of waiting and for every Rs 1,000."""
    stars = 0.6 * view.dish.rating + 0.4 * view.dish.restaurant.rating
    return stars - view.eta_minutes / 30 - view.dish.price / 1000


def find_only_dish(views: list[DishView], query: str) -> str | None:
    """The one dish that is left, whatever its size. None when the user asked for it by name."""
    names = {view.dish.name.split(" (")[0] for view in views}
    if len(names) != 1:
        return None
    name = names.pop()
    was_named = set(split_words(name)) & set(split_words(query))
    return None if was_named else name


def sort_results(results: list[RestaurantResult], sort_by: str) -> None:
    """Sort restaurants, and the dishes inside each one, by the same key."""
    restaurant_keys = {
        "best": lambda result: -max(map(score, result.matches)),
        "rating": lambda result: (-result.restaurant.rating, result.fastest_eta),
        "eta": lambda result: (result.fastest_eta, -result.restaurant.rating),
        "price": lambda result: (result.lowest_price, -result.restaurant.rating),
    }
    dish_keys = {
        "best": lambda view: -score(view),
        "rating": lambda view: (-view.dish.rating, view.dish.price),
        "eta": lambda view: (view.eta_minutes, -view.dish.rating),
        "price": lambda view: (view.dish.price, -view.dish.rating),
    }
    results.sort(key=restaurant_keys[sort_by])
    for result in results:
        result.matches.sort(key=dish_keys[sort_by])


def name_safety_reason(reasons: list[str]) -> str | None:
    """The one reason to count, when only an allergy or the diet keeps this dish out."""
    if not reasons or not set(reasons) <= {"allergen_conflict", "diet_conflict"}:
        return None
    return "allergen_conflict" if "allergen_conflict" in reasons else "diet_conflict"


def tidy_query(query: str) -> str:
    """Remove words that would be mistaken for a dish, and correct the words for an allergy."""
    text = re.sub(r"\banaphyla\w+", "allergic", query.lower())
    # Reads 'alergic', 'allegic' and 'allregic' as allergic.
    text = re.sub(r"\bal+[er]+g", "allerg", text)
    # 'Pure veg' describes a person, not one dish.
    text = re.sub(r"\bpure[\s-]*veg(?:etarian)?\b", "vegetarian", text)
    return re.sub(r"\w+", lambda word: "" if word[0] in SERVING_WORDS else word[0], text)


def is_food(name: str, query: str, vocabulary: set[str]) -> bool:
    """False for the cutlery in 'no cutlery', which must not be saved like an allergy."""
    is_known = name in WORDS_BY_ALLERGEN or name in vocabulary
    return is_known or is_named_as_allergy(name, tidy_query(query))


def drop_restaurant_names(words: list[str], query: str, matching: list[Dish]) -> list[str]:
    """Leave out words that belong to the name of a restaurant that was found."""
    found_names = {
        dish.restaurant.name for dish in matching if names_restaurant(query, dish.restaurant)
    }
    name_words = split_words(" ".join(found_names))
    return [word for word in words if word not in name_words]


def search_restaurants(db: Session, user: User, filters: SearchFilters) -> SearchResult:
    """Find restaurants in the user's city with dishes this user can safely order."""
    dishes = load_city_dishes(db, user.address.city)
    vocabulary = menu_vocabulary(dishes)
    matching_dishes, meaning = dishes, QueryMeaning()
    query = filters.query or ""
    if query.strip():
        query, dishes = leave_out_restaurants(drop_harmless_negatives(query), dishes)
        matching_dishes = dishes
    if query.strip():
        meaning = read_query(tidy_query(query), vocabulary)
        matching_dishes = match_query(dishes, query, meaning)
    avoided = normalise_allergens(meaning.avoid)
    avoided += find_missed_allergies(tidy_query(query), avoided, meaning.menu_words)
    avoided = keep_foods(avoided)

    diets = meaning.diets + ([filters.diet] if filters.diet else [])
    allergens = avoided + filters.exclude_allergens
    limits = combine_limits(user, db.get(Cart, user.id), diets, allergens)
    allowed, left_out, closed_names = [], Counter(), set()
    unsafe = Counter()
    for dish in matching_dishes:
        view = view_dish(dish, user, limits)
        reasons = reasons_to_leave_out(view, filters)
        left_out.update(set(reasons))
        safety_reason = name_safety_reason(reasons)
        if safety_reason:
            unsafe[safety_reason] += 1
        if not reasons:
            allowed.append(view)
        if not dish.restaurant.is_open and "other_cuisine" not in reasons:
            closed_names.add(dish.restaurant.name)

    results = group_by_restaurant(allowed, user.address)
    sort_results(results, filters.sort_by)

    similar_names = []
    if query and not matching_dishes:
        restaurant_names = {dish.restaurant.name for dish in dishes}
        similar_names = find_similar_names(sorted(restaurant_names), query)

    return SearchResult(
        restaurants=results[: filters.limit],
        total_restaurants=len(results),
        limits=limits,
        fitting_dishes=len(allowed),
        only_dish=find_only_dish(allowed, query),
        unsafe_dishes=dict(unsafe),
        left_out_dishes=dict(left_out),
        closed_restaurants=sorted(closed_names),
        meaning=meaning,
        avoided_foods=[food for food in avoided if is_food(food, query, vocabulary)],
        ignored_words=drop_restaurant_names(meaning.ignored, query, matching_dishes),
        unmatched_words=drop_restaurant_names(meaning.unknown_words, query, matching_dishes),
        similar_restaurant_names=similar_names,
        cuisines_in_city=list_cuisines(db, user.address.city),
    )


def list_fitting_dishes(db: Session, limits: FoodLimits) -> tuple[list[str], int]:
    """The names of all dishes someone with these limits can eat, in every city, and the total."""
    dishes = db.scalars(select(Dish)).all()
    fitting = [dish.name for dish in dishes if not find_food_blocks(dish, limits)]
    return fitting, len(dishes)


def get_menu(
    db: Session, user: User, restaurant_id: str, diet: str | None, exclude_allergens: list[str]
) -> tuple[Restaurant, list[DishView], FoodLimits]:
    """Return the full menu, dishes this user can order first, and the limits applied."""
    restaurant = db.get(Restaurant, restaurant_id.strip().upper())
    if restaurant is None:
        message = f"No restaurant has id {restaurant_id}. Search for its name first."
        raise TwiggyError("RESTAURANT_NOT_FOUND", message, 404)
    diets = [diet] if diet else []
    limits = combine_limits(user, db.get(Cart, user.id), diets, exclude_allergens)
    views = [view_dish(dish, user, limits) for dish in restaurant.dishes]
    views.sort(key=lambda view: (len(view.blocks) > 0, view.dish.id))
    return restaurant, views, limits
