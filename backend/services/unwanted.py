import re

from backend.models import Dish
from backend.services.search_words import names_restaurant
from backend.services.words import split_words

# 'I am not vegetarian' and 'not too sweet' forbid no food.
FORBIDS_NOTHING = re.compile(
    r"\b(?:not|never|isn['’]t|aren['’]t)\s+(?:a |an |pure |really |even )*veg(?:etarian|gie)?s?\b"
    r"|\bnot\s+(?:(?:too|very|so|that|overly)\s+)+(?:sweet|meetha|salty|sour|big|small)\b",
    re.I,
)
NOT_FROM = re.compile(
    r"\b(?:(?:not|never) (?:from|at)|(?:except|avoid|other than|anywhere but)(?: from| at)?) (.+)$",
    re.I,
)
# Said after 'no', or beside an allergy, without being a food.
NOT_A_FOOD = set(
    "se ko ka ki cutlery cutleries spoon spoons fork forks straw straws plastic tissue tissues "
    "napkin napkins bag bags contact rush hurry".split()
)


def drop_harmless_negatives(query: str) -> str:
    """Taken out before the query is read, so they are never saved as a diet or an allergy."""
    return FORBIDS_NOTHING.sub(" ", query)


def leave_out_restaurants(query: str, dishes: list[Dish]) -> tuple[str, list[Dish]]:
    """'Dosa, not from Chaat Hub 1' searches the other restaurants."""
    match = NOT_FROM.search(query)
    if not match:
        return query, dishes
    after = " ".join(split_words(match[1]))
    unwanted = {
        dish.restaurant.name
        for dish in dishes
        if after.startswith(cut_number(dish.restaurant.name))
        and names_restaurant(after, dish.restaurant)
    }
    if not unwanted:
        return query, dishes
    base_name = cut_number(max(unwanted, key=len))
    rest = re.sub(rf"^{re.escape(base_name)}( \d+)?", "", after)
    kept = [dish for dish in dishes if dish.restaurant.name not in unwanted]
    return f"{query[: match.start()]} {rest}", kept


def cut_number(restaurant_name: str) -> str:
    """'chaat hub' for 'Chaat Hub 1'."""
    return " ".join(split_words(restaurant_name)[:-1])


def keep_foods(words: list[str]) -> list[str]:
    return [word for word in words if word not in NOT_A_FOOD]
