import re

from backend.agent.menu_words import list_dish_names, load_food_words
from backend.agent.phrases import split_sentences
from backend.agent.replies import asks_to_remove
from backend.services.words import split_words

# The highest spice level that may be called mild.
MILD = 1
WANTS_MILDER = re.compile(
    r"\bless(?:er)? (?:\w+ )?(?:spic\w+|hot|masala|teekh\w*|tikh\w*|chilli)\b|\bmilder\b"
    r"|(?<!not )\btoo (?:spicy|hot)\b|\b(?:reduce|lower) (?:the )?spic\w+"
    r"|\bkam (?:teekh\w*|tikh\w*|spicy|mirch\w*|masal\w*)"
    r"|\b(?:teekh\w*|tikh\w*|spicy|mirch\w*|masala) (?:thoda )?kam\b"
    r"|कम (?:तीख|मिर्च|मसाल|स्पाइसी)|(?:तीखा|मिर्च|मसाला) (?:थोड़ा )?कम"
)
# 'Add a dosa, less spicy' is not about a dish they have already.
NOT_COMPARED = re.compile(r"\b(?:add|also|bhi)\b|\baur ek\b|भी")
SWAPS = re.compile(r"\b(?:swap|change|replace|make|badal\w*|it|its|this|isse|iski|iska)\b|बदल|इस")
SAYS_MILD = re.compile(r"\bmild\b|माइल्ड")
SAYS_MILDER = re.compile(
    r"\bmilder\b|\bless (?:spicy|hot)\b|\bkam (?:teekh\w*|tikh\w*|spicy)|कम (?:तीख|स्पाइसी)"
)
SAYS_THERE_IS_NONE = re.compile(r"\b(?:no|not|nahi|nahin)\b|n['’]t\b|नहीं")

WANTS_OTHER_DISH = re.compile(r"\b(?:something|another|other|different|kuch|koi)\b|कुछ|कोई|दूसर")
# They do not replace a main dish, although they are always milder.
SIDES_AND_SWEETS = {
    "Jeera Rice", "Gulab Jamun", "Rasmalai", "Fruit Custard", "Chocolate Brownie", "Peanut Chikki"
}  # fmt: skip
ASKS_TO_SWAP = re.compile(r"\b(?:swap|replace|instead|badal\w*|badle|jagah)\b|बदल|जगह")
# 'Remove it, I want biryani' names the next dish, not the one to remove.
WANTS_SOMETHING_NEW = re.compile(
    r"\b(?:it|this|that|these|them|isko|ise|inko|usko|yeh|want|chahiye|mangwa\w*|instead|add|give|"
    r"get|order|all|everything|sab|badal\w*|jagah)\b|इसे|इसको|चाहिए|सब"
)
# 'Also something sweet' belongs beside the dish they have.
WANTS_BOTH = re.compile(
    r"\b(?:also|add|and|aur|bhi|with|too|well|plus|extra|more|both|sath|saath|side|starter|"
    r"for (?:my|him|her|them|us|two|both)|sweet\w*|meeth\w*|mith\w*|dessert\w*|drink\w*|thand\w*|"
    r"cold)\b|और|भी|साथ|मीठ|ठंड"
)
NEW_PART = re.compile(r"[;:—]|\b(?:but|however|so|lekin|magar)\b", re.I)
CLAUSES = re.compile(
    rf"{NEW_PART.pattern}|\b(?:here are|here is|here['’]s|these|choose|yeh)\b", re.I
)
# 'No dosa', 'without egg' and 'milder than the paneer' do not say that a card shows it.
NOT_ABOUT_CARDS = re.compile(
    r"\b(?:no|not|none|without|avoid\w*|free|unavailable|contain\w*|conflict\w*|exclud\w*|"
    r"unsafe|allerg\w*|than|instead|replac\w*|swap\w*|except|nahi|nahin|bina|jagah)\b|n['’]t\b"
)
SAYS_SAME_RESTAURANT = re.compile(
    r"\b(?:same|this|that|your|isi|usi) restaurant\b|\brestaurant in your cart\b"
    r"|(?:इसी|उसी) रेस्टोरेंट"
)
ABOUT_LIMITS = re.compile(r"allerg|intoleran|\b(?:limit|budget|diet|avoid\w*)\b|एलर्ज")
NEXT_REQUEST = re.compile(r"[,.;!?\n]|\b(?:and|aur|then|phir|but|instead)\b")
REFUSES = re.compile(r"\b(?:dont|do not|not|never|mat|nahi|nahin)\b|n['’]t\b")
SAYS_HOW_MANY = re.compile(r"\d|\b(?:one|two|three|four|five|half|ek)\b")
# In 'remove the butter from the paneer' the paneer stays.
FROM_CART = re.compile(
    r"\b(?:from|out of|off)\s+(?:the |my |this )?(?:cart|order|list)\b|\bcart se\b"
)
FROM_DISH = re.compile(r"\b(?:from|out of|off|se)\b")


def kind_of(dish: dict) -> str:
    """The name without its size, as in 'Pani Puri (Large)'."""
    return dish["name"].split(" (")[0]


def name_words(dish: dict) -> set[str]:
    return set(split_words(kind_of(dish)))


def list_named(message: str, dishes: list[dict]) -> list[dict]:
    """The dishes a message names, also with only one word, as in 'the paneer'."""
    said = set(split_words(message))
    in_full = [dish for dish in dishes if name_words(dish) <= said]
    return in_full or [dish for dish in dishes if name_words(dish) & said]


def find_spice_limit(message: str, in_cart: list[dict], offered: list[dict]) -> int | None:
    """The highest spice level that is less spicy than what they have. None for other wishes.

    Below 0 means that nothing can be milder.
    """
    text = message.lower()
    if not WANTS_MILDER.search(text):
        return None
    named = list_named(text, in_cart)
    if not named and NOT_COMPARED.search(text):
        return None
    if offered and not named:
        return max(min(dish["spice_level"] for dish in offered) - 1, 0)
    compared = named or in_cart
    if not compared:
        return None
    limit = max(dish["spice_level"] for dish in compared) - 1
    # 'Show me something less spicy' can still be answered with the mildest dishes.
    return limit if named or SWAPS.search(text) else max(limit, 0)


def is_same_dish(message: str, dish: dict, items: list[dict]) -> bool:
    """'Swap it for something milder' does not want the same dish in another size."""
    names = {kind_of(item) for item in items}
    return bool(WANTS_OTHER_DISH.search(message.lower())) and kind_of(dish) in names


def drop_false_mild(text: str, dishes: list[dict], spice_limit: int | None) -> str:
    """Leave out a sentence that calls a dish mild or less spicy when it is not."""
    hottest = max((dish["spice_level"] for dish in dishes), default=0)
    highest_milder = MILD if spice_limit is None else spice_limit
    kept = []
    for sentence in split_sentences(text):
        said = sentence.lower()
        is_wrong = bool(SAYS_MILD.search(said)) and hottest > MILD
        is_wrong = is_wrong or bool(SAYS_MILDER.search(said)) and hottest > highest_milder
        if not is_wrong or SAYS_THERE_IS_NONE.search(said):
            kept.append(sentence)
    return " ".join(kept)


def drop_same_restaurant(text: str) -> str:
    """Leave out 'close options from your restaurant' when every dish is from another one."""
    kept = [part for part in split_sentences(text) if not SAYS_SAME_RESTAURANT.search(part.lower())]
    return " ".join(kept)


def says_none(text: str) -> bool:
    return bool(SAYS_THERE_IS_NONE.search(text.lower()))


def find_fuller_name(message: str, dish: dict) -> str:
    """'Mysore Masala Dosa' when they named that and this is only a Masala Dosa. Else empty."""
    said = " ".join(split_words(message.lower()))
    own = " ".join(split_words(kind_of(dish)))
    for name in list_dish_names():
        fuller = " ".join(split_words(name))
        is_fuller = own != fuller and re.search(rf"\b{re.escape(own)}\b", fuller)
        if is_fuller and fuller in said and own not in said.replace(fuller, " "):
            return name
    return ""


def wants_swap(message: str) -> bool:
    return bool(ASKS_TO_SWAP.search(message.lower()))


def is_poor_swap(message: str, dish: dict, items: list[dict]) -> bool:
    """Plain rice or a sweet in place of a curry, when they did not ask for it."""
    text = message.lower()
    is_swap = wants_swap(text) or WANTS_MILDER.search(text)
    was_named = name_words(dish) & set(split_words(text))
    had_main = any(kind_of(item) not in SIDES_AND_SWEETS for item in items)
    is_side = kind_of(dish) in SIDES_AND_SWEETS
    return bool(is_swap and is_side and had_main and not was_named)


def find_missing_dish(message: str, items: list[dict]) -> str:
    """'Remove the biryani' with no biryani in the cart. Empty when the wish is about the cart."""
    text = message.lower()
    named = load_food_words() & set(split_words(text))
    in_cart = {word for item in items for word in split_words(item["name"])}
    if not named or named & in_cart or WANTS_SOMETHING_NEW.search(text):
        return ""
    return " ".join(word for word in split_words(text) if word in named)


def is_new_wish(message: str) -> bool:
    """'Something spicy' after an order was shown is another idea, not one more dish."""
    text = message.lower()
    return not WANTS_BOTH.search(text) and not load_food_words() & set(split_words(text))


def drop_other_foods(text: str, dishes: list[dict]) -> str:
    """Leave out 'these chicken dishes' when no card shows chicken."""
    known = " ".join(f"{dish['name']} {dish.get('restaurant_name') or ''}" for dish in dishes)
    others = load_food_words() - set(split_words(known))
    kept = []
    for sentence in split_sentences(text):
        end = find_false_clause(sentence, others)
        if end is None:
            kept.append(sentence)
        elif before := sentence[:end].strip(" ,;:—"):
            kept.append(f"{before}.")
    return " ".join(kept)


def find_false_clause(sentence: str, others: frozenset[str]) -> int | None:
    """Where the first part begins that names a food nobody sees."""
    starts = [0, *(match.start() for match in CLAUSES.finditer(sentence))]
    for start, end in zip(starts, [*starts[1:], len(sentence)], strict=True):
        clause = sentence[start:end].lower()
        if others & set(split_words(clause)) and not NOT_ABOUT_CARDS.search(clause):
            parts = [match.start() for match in NEW_PART.finditer(sentence[: start + 1])]
            return parts[-1] if parts else 0
    return None


def find_dishes_to_remove(message: str, items: list[dict]) -> list[dict]:
    """Lines of the cart that a message clearly wants out. Anything unclear is left out."""
    text = message.lower()
    if ABOUT_LIMITS.search(text):
        return []
    found = []
    for request in NEXT_REQUEST.split(text):
        if not asks_to_remove(request) or REFUSES.search(request):
            continue
        request = FROM_CART.sub(" ", request)
        named = [] if FROM_DISH.search(request) else list_named(request, items)
        is_partly = SAYS_HOW_MANY.search(request) and any(line["quantity"] > 1 for line in named)
        if len(named) == 1 and not is_partly and named[0] not in found:
            found.append(named[0])
    return found


def find_dish_elsewhere(message: str, dishes: list[dict], restaurant: str) -> dict | None:
    """A dish they named in full that only other restaurants have."""
    said = set(split_words(message))
    named = [dish for dish in dishes if name_words(dish) <= said]
    if any(dish["restaurant_name"] == restaurant for dish in named):
        return None
    return named[0] if named else None
