import re
from dataclasses import dataclass

from backend.models import Dish

DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "jain": "jain",
    "eggetarian": "eggetarian",
    "eggitarian": "eggetarian",
    "nonveg": "nonveg",
    "nonvegetarian": "nonveg",
}

TRACKED_ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"}

# Everyday words mapped to the allergen names used in the dataset.
ALLERGEN_ALIASES = {
    "nut": ["peanut", "tree_nut"],
    "groundnut": ["peanut"],
    "moongphali": ["peanut"],
    "cashew": ["tree_nut"],
    "almond": ["tree_nut"],
    "walnut": ["tree_nut"],
    "pistachio": ["tree_nut"],
    "milk": ["dairy"],
    "lactose": ["dairy"],
    "cheese": ["dairy"],
    "paneer": ["dairy"],
    "butter": ["dairy"],
    "ghee": ["dairy"],
    "wheat": ["gluten"],
    "maida": ["gluten"],
    "soya": ["soy"],
    "soybean": ["soy"],
    "tofu": ["soy"],
    "prawn": ["shellfish"],
    "shrimp": ["shellfish"],
    "crab": ["shellfish"],
    "lobster": ["shellfish"],
    "seafood": ["shellfish", "fish"],
}


@dataclass(frozen=True)
class Block:
    """One reason a dish must not be ordered by this user."""

    code: str
    message: str


def normalise_diet(text: str) -> str | None:
    letters_only = re.sub(r"[^a-z]", "", text.lower())
    return DIET_ALIASES.get(letters_only)


def find_known_allergens(name: str) -> list[str]:
    """Look a single name up in the tracked allergens and the everyday words."""
    singular = name.removesuffix("s")
    if singular in TRACKED_ALLERGENS:
        return [singular]
    return ALLERGEN_ALIASES.get(singular, [])


def normalise_allergens(names: list[str]) -> list[str]:
    """Turn user wording such as 'Peanuts' or 'dairy products' into allergen names."""
    result = set()
    for name in names:
        cleaned = re.sub(r"[^a-z]+", "_", name.lower()).strip("_")
        known = find_known_allergens(cleaned)
        if not known:
            for word in cleaned.split("_"):
                known = known + find_known_allergens(word)
        if known:
            result.update(known)
        elif cleaned:
            result.add(cleaned)
    return sorted(result)


def untracked_allergens(allergens: list[str]) -> list[str]:
    """Allergens the dataset has no labels for, so safety cannot be promised."""
    return [name for name in allergens if name not in TRACKED_ALLERGENS]


def breaks_diet(dish: Dish, diet: str) -> bool:
    if diet == "nonveg":
        return False
    if diet == "eggetarian":
        return dish.veg_type == "nonveg"
    if diet == "jain":
        return dish.veg_type != "veg" or not dish.jain_friendly
    return dish.veg_type != "veg"


def contains_allergen(dish: Dish, allergen: str) -> bool:
    """Check the label, then the dish name, which catches cases like fish in 'Fish Fry'."""
    if allergen in dish.allergens:
        return True
    readable = allergen.replace("_", " ")
    whole_word = rf"\b{re.escape(readable)}s?\b"
    return re.search(whole_word, dish.name.lower()) is not None


def find_blocks(dish: Dish, diet: str, allergens: list[str]) -> list[Block]:
    """List every diet and allergen reason that stops this user ordering this dish."""
    blocks = []
    if breaks_diet(dish, diet):
        blocks.append(Block("DIET_CONFLICT", f"{dish.name} does not fit a {diet} diet."))
    for allergen in allergens:
        if contains_allergen(dish, allergen):
            readable = allergen.replace("_", " ")
            blocks.append(Block("ALLERGEN_CONFLICT", f"{dish.name} contains {readable}."))
    return blocks
