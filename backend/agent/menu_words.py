import json
import re
from functools import lru_cache
from pathlib import Path

from backend.services.search_words import DESCRIPTIVE_WORDS
from backend.services.words import split_words, tokenise

DATA_FOLDER = Path(__file__).parent.parent / "data"
# Words that may stand in a choice beside a dish, such as 'Another sweet'.
CHOICE_WORDS = DESCRIPTIVE_WORDS | set(
    "another different other else sweet savoury drink cold filling comfort indian style veg "
    "vegetarian vegan jain egg fish seafood meal snack rice bread curry surprise cuisine new same "
    "no not yes both one two three four under cheapest fastest top rated usual".split()
)

# In dish names, but also said about any food.
LOOSE_WORDS = set(
    "veg masala butter fruit bowl grilled fried fry dum tikka mysore lemon curry".split()
)
# Below this a number counts portions or people.
SMALLEST_PRICE = 20
PRICE_IN_WORDS = re.compile(
    r"\b(?:hundred|thousand|fifty|twenty|thirty|forty|sixty|seventy|eighty|ninety|sau|so rupa\w*|"
    r"hazaa?r|pachaa?s|dhai|dedh|budget)\b|सौ|हज़ार|हजार|पचास|ढाई|डेढ़|बजट"
)


@lru_cache
def load_menu_words() -> frozenset[str]:
    """Every word in a dish name or a cuisine, so Genie never suggests a dish nobody sells."""
    dishes = json.loads((DATA_FOLDER / "dishes.json").read_text(encoding="utf-8"))
    restaurants = json.loads((DATA_FOLDER / "restaurants.json").read_text(encoding="utf-8"))
    names = {dish["name"] for dish in dishes} | {place["cuisine"] for place in restaurants}
    return frozenset(word for name in names for word in split_words(name))


@lru_cache
def list_dish_names() -> list[str]:
    """Each dish once, without its size. The hearing model listens for these."""
    dishes = json.loads((DATA_FOLDER / "dishes.json").read_text(encoding="utf-8"))
    return sorted({dish["name"].split(" (")[0] for dish in dishes})


@lru_cache
def load_food_words() -> frozenset[str]:
    """Words that name what a dish is made of or what it is, such as 'chicken' and 'dosa'."""
    words = {word for name in list_dish_names() for word in split_words(name)}
    return frozenset(words - LOOSE_WORDS)


@lru_cache
def load_restaurant_names() -> frozenset[str]:
    restaurants = json.loads((DATA_FOLDER / "restaurants.json").read_text(encoding="utf-8"))
    return frozenset(place["name"].lower() for place in restaurants)


def is_restaurant_name(choice: str) -> bool:
    return choice.strip().lower() in load_restaurant_names()


def find_restaurants(message: str) -> list[str]:
    """The restaurants a message names in full, in small letters."""
    text = " ".join(message.lower().split())
    names = re.findall(r"(?=\b(\w+ \w+ \d+)\b)", text)
    return [name for name in names if name in load_restaurant_names()]


def is_dish_name(query: str) -> bool:
    """True for 'chilli paneer', but not for a single word such as 'paneer'."""
    words = set(split_words(query))
    return len(words) > 1 and any(words <= set(split_words(name)) for name in list_dish_names())


def find_missing_words(message: str, *found: str) -> set[str]:
    """Menu words of a message that no found text has, such as 'egg' for a plain fried rice."""
    text = " ".join(message.lower().split())
    for name in find_restaurants(message):
        text = text.replace(name, " ")
    known = {word for part in found for word in split_words(part)}
    return (set(split_words(text)) & load_menu_words()) - known


def is_on_menu(choice: str) -> bool:
    known = load_menu_words() | CHOICE_WORDS
    return all(word in known or word.isdigit() for word in split_words(choice))


def list_amounts(message: str) -> list[str]:
    """The numbers in a message, without the ones that belong to a restaurant name."""
    text = " ".join(message.lower().replace(",", "").split())
    for name in re.findall(r"\b\w+ \w+ \d+\b", text):
        # Only a whole name counts, or 'at this point 200 is my max' would lose its limit.
        if name in load_restaurant_names():
            text = text.replace(name, " ")
    return re.findall(r"\d+", text)


def names_a_price(messages: list[str]) -> bool:
    """True when any message has an amount of money, in digits or in words."""
    amounts = [int(number) for message in messages for number in list_amounts(message)]
    has_words = any(PRICE_IN_WORDS.search(message.lower()) for message in messages)
    return has_words or any(amount >= SMALLEST_PRICE for amount in amounts)


def find_name_numbers(message: str) -> list[str]:
    """The numbers that only belong to a restaurant name, such as 50 in 'Spice Point 50'."""
    numbers = re.findall(r"\d+", message.replace(",", ""))
    return [number for number in numbers if number not in list_amounts(message)]


def is_from_name(amount: int, message: str) -> bool:
    """True for the 50 in 'a pani puri from Spice Point 50'."""
    return str(amount) in find_name_numbers(message)


def only_names_veg_dishes(messages: list[str]) -> bool:
    """'Ek veg thali' names one dish. It does not make the whole order vegetarian."""
    dish_words = load_menu_words() | {"थाली", "बिरयानी", "मंचूरियन", "नूडल्स"}
    is_found = False
    for message in messages:
        words = tokenise(message)
        if {"vegetarian", "pureveg", "शाकाहारी", "shakahari"} & set(words):
            return False
        for position, word in enumerate(words):
            before = words[position - 1] if position else ""
            if word not in ("veg", "वेज") or before == "non":
                continue
            following = words[position + 1] if position + 1 < len(words) else ""
            if before == "pure" or following not in dish_words:
                return False
            is_found = True
    return is_found
