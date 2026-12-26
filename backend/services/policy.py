import re
from dataclasses import dataclass

from backend.errors import TwiggyError
from backend.models import Cart, Dish, User
from backend.services.allergens import normalise_allergens, read_typo, untracked_allergens
from backend.services.words import split_words

PROFILE_DIETS = ("veg", "jain", "eggetarian", "nonveg")

# Vegan can be asked for in chat, but the profile only has the four diets above.
DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "pureveg": "veg",
    "purevegetarian": "veg",
    "vegonly": "veg",
    "vegetarianonly": "veg",
    "jain": "jain",
    "jainveg": "jain",
    "jainvegetarian": "jain",
    "eggetarian": "eggetarian",
    "eggitarian": "eggetarian",
    "nonveg": "nonveg",
    "nonvegetarian": "nonveg",
    "vegan": "vegan",
}


# Dishes made with a meat that their name does not say.
MEAT_IN_DISH = {
    "mutton": ("rogan josh",),
    "lamb": ("rogan josh", "mutton"),
    "goat": ("rogan josh", "mutton"),
}
# The dataset has no labels for these, but Jain food is made without them.
NOT_IN_JAIN_FOOD = ("onion", "garlic")


@dataclass(frozen=True)
class FoodLimits:
    """Everything a dish must respect. A dish has to fit every diet in the list."""

    diets: tuple[str, ...]
    allergens: tuple[str, ...]


@dataclass(frozen=True)
class Block:
    """One reason a dish must not be ordered by this user."""

    dish_id: str
    code: str
    message: str


def normalise_diet(text: str) -> str:
    letters_only = re.sub(r"[^a-z]", "", text.lower())
    if letters_only not in DIET_ALIASES:
        known_diets = ", ".join([*PROFILE_DIETS, "vegan"])
        message = f"Diet must be one of: {known_diets}. Foods to avoid go in exclude_allergens."
        raise TwiggyError("UNKNOWN_DIET", message)
    return DIET_ALIASES[letters_only]


def combine_limits(
    user: User, cart: Cart | None, diets: list[str] = (), allergens: list[str] = ()
) -> FoodLimits:
    """Join the profile with limits named in chat. Limits are only ever added."""
    all_diets = {user.diet, *(normalise_diet(diet) for diet in diets)}
    all_allergens = {*normalise_allergens(user.allergens), *normalise_allergens(allergens)}
    if cart is not None:
        all_diets.update(cart.extra_diets)
        all_allergens.update(cart.extra_allergens)
    if len(all_diets) > 1:
        all_diets.discard("nonveg")
    return FoodLimits(tuple(sorted(all_diets)), tuple(sorted(all_allergens)))


def find_label_gaps(limits: FoodLimits) -> list[str]:
    """Warn about limits the dataset has no labels for, so safety cannot be promised."""
    warnings = []
    for allergen in untracked_allergens(limits.allergens):
        name = allergen.replace("_", " ")
        if meant := read_typo(allergen):
            foods = " and ".join(food.replace("_", " ") for food in meant)
            warnings.append(f"'{name}' was read as {foods}. Please check that this is right.")
            continue
        advice = "Please check with the restaurant."
        if allergen in NOT_IN_JAIN_FOOD:
            advice = "Only Jain-friendly dishes are allowed, because they are made without it."
        warnings.append(f"Twiggy has no {name} labels. {advice}")
    if "vegan" in limits.diets:
        warnings.append(
            "Twiggy has no vegan labels. Showing vegetarian dishes without dairy; please check."
        )
    return warnings


def breaks_diet(dish: Dish, diet: str) -> bool:
    if diet == "nonveg":
        return False
    if diet == "eggetarian":
        return dish.veg_type == "nonveg"
    if diet == "jain":
        return dish.veg_type != "veg" or not dish.jain_friendly
    if diet == "vegan":
        return dish.veg_type != "veg" or "dairy" in dish.allergens
    if diet == "veg":
        return dish.veg_type != "veg"
    raise ValueError(f"Unknown diet {diet}")


def contains_allergen(dish: Dish, allergen: str) -> bool:
    """Check the label, then the dish name, which catches cases like fish in 'Fish Fry'."""
    if allergen in dish.allergens:
        return True
    if allergen == "meat":
        return dish.veg_type == "nonveg"
    if allergen in NOT_IN_JAIN_FOOD:
        return not dish.jain_friendly
    words_in_name = split_words(dish.name)
    if any(set(name.split()) <= set(words_in_name) for name in MEAT_IN_DISH.get(allergen, ())):
        return True
    allergen_words = split_words(allergen.replace("_", " "))
    # An emoji has no words to compare, and must not match every dish.
    return bool(allergen_words) and all(word in words_in_name for word in allergen_words)


def find_food_blocks(dish: Dish, limits: FoodLimits) -> list[Block]:
    """List every diet and allergen reason that stops this user ordering this dish."""
    blocks = []
    for diet in limits.diets:
        if breaks_diet(dish, diet):
            message = f"{dish.name} does not fit a {diet} diet."
            blocks.append(Block(dish.id, "DIET_CONFLICT", message))
    for allergen in limits.allergens:
        if contains_allergen(dish, allergen):
            verb = "may contain" if allergen in NOT_IN_JAIN_FOOD else "contains"
            message = f"{dish.name} {verb} {allergen.replace('_', ' ')}."
            blocks.append(Block(dish.id, "ALLERGEN_CONFLICT", message))
    return blocks
