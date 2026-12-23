from backend.services.allergens import look_up_exact

PUNCTUATION = set(",;.!?")
LIST_WORDS = {"and", "or", "aur", "ya", "nor", "और", "या"}

# 'no eggs' and 'allergic to eggs' name what follows. 'egg free' and 'egg nahi' name what came
# before.
WORDS_BEFORE_FOOD = set(
    "no not non never nothing without except avoid exclude skip minus remove hold leave "
    "bina बिना".split()
)
WORDS_AFTER_FOOD = {"nahi", "nahin", "mat", "नहीं", "मत"}
ALLERGY_WORDS = {"allergic", "allergy", "intolerant", "intolerance"}
# In 'not too spicy paneer' the 'not' is about the spice, so paneer is still wanted.
DISH_QUALITIES = {"spicy", "spice", "hot", "oily", "heavy", "expensive", "costly"}
DEGREE_WORDS = {"too", "very", "so", "that", "much", "more", "less"}
END_OF_NEGATIVE = {"but", "with", "please", "only", "just", "i"}
# None of these name a dish.
NEGATION_WORDS = (
    LIST_WORDS | WORDS_BEFORE_FOOD | WORDS_AFTER_FOOD | ALLERGY_WORDS | END_OF_NEGATIVE | {"free"}
)


def is_allergen(word: str) -> bool:
    return bool(look_up_exact(word))


def rest_of_clause(tokens: list[str], start: int) -> list[str]:
    """The words from a position up to the next punctuation mark."""
    words = []
    for token in tokens[start:]:
        if token in PUNCTUATION:
            break
        words.append(token)
    return words


def continues_list(tokens: list[str], comma: int, fillers: set[str]) -> bool:
    """True for 'no nuts, eggs or mushrooms' but not for 'no nuts, paneer tikka'."""
    clause = rest_of_clause(tokens, comma + 1)
    while clause and clause[0] in fillers:
        clause.pop(0)
    if not clause or not is_allergen(clause[0]):
        return False
    return len(clause) == 1 or clause[1] in fillers


def is_about_quality(tokens: list[str], position: int) -> bool:
    """True for 'not too spicy' and 'no more than 300', which name no food to avoid."""
    following = [w for w in rest_of_clause(tokens, position + 1) if w not in DEGREE_WORDS]
    if not following:
        return False
    if following[0] == "than":
        return True
    # 'No spicy peanuts' still avoids peanuts, unlike 'not spicy'.
    return tokens[position] in {"not", "non"} and following[0] in DISH_QUALITIES


def food_before(tokens: list[str], position: int, fillers: set[str]) -> set[int]:
    """Positions of the food named just before a word like 'free', such as 'soy and egg free'."""
    last = position - 1
    if last < 0 or tokens[last] in fillers | PUNCTUATION | LIST_WORDS:
        return set()
    found = {last}
    # 'soy and egg free': step back over 'and' or a comma to the allergen before it.
    not_food = fillers | PUNCTUATION | LIST_WORDS
    joiner = last - 1
    has_list_word = False
    while joiner > 0 and is_allergen(tokens[joiner - 1]):
        is_whole_item = joiner == 1 or tokens[joiner - 2] in not_food
        if tokens[joiner] in LIST_WORDS:
            has_list_word = True
        # In 'chilli paneer, soy free' the paneer is part of a dish, so it is still wanted.
        elif tokens[joiner] != "," or not (has_list_word or is_whole_item):
            break
        found.add(joiner - 1)
        joiner -= 2
    return found


def names_food_before(tokens: list[str], position: int) -> bool:
    """Decide which side of 'allergy' or 'nahi' the food is on."""
    following = rest_of_clause(tokens, position + 1)
    if following[:1] == ["to"]:
        return False
    has_allergen_before = position > 0 and is_allergen(tokens[position - 1])
    has_allergen_after = any(is_allergen(word) for word in following)
    return has_allergen_before or not has_allergen_after


def find_avoided(tokens: list[str], fillers: set[str]) -> set[int]:
    """Return the positions of the foods a user does not want."""
    avoided = set()
    is_avoiding = False
    has_named_food = False
    describes_quality = False
    for position, token in enumerate(tokens):
        previous = tokens[position - 1] if position else ""
        food = set()
        if token == "free":
            # 'egg free'
            avoided |= food_before(tokens, position, fillers)
            continue
        if token in ALLERGY_WORDS | WORDS_AFTER_FOOD and names_food_before(tokens, position):
            food = food_before(tokens, position, fillers)
        if food:
            # 'nut allergy' or 'paneer nahi'
            avoided |= food
        elif token in WORDS_BEFORE_FOOD | ALLERGY_WORDS | WORDS_AFTER_FOOD:
            # 'no', or 'allergic' in 'allergic to eggs'
            is_avoiding = True
            has_named_food = False
            describes_quality = is_about_quality(tokens, position)
        elif token.endswith(("free", "less")) and is_allergen(token):
            # 'eggless'
            avoided.add(position)
        elif token in PUNCTUATION:
            # 'no nuts, eggs' goes on, but 'no nuts, chicken biryani' does not.
            is_avoiding = is_avoiding and continues_list(tokens, position, fillers)
            describes_quality = False
        elif token in LIST_WORDS:
            # 'not spicy or peanuts': the list goes back to things to avoid.
            describes_quality = False
        elif token in END_OF_NEGATIVE:
            # 'no chicken but paneer'. In 'nothing with nuts' no food was named yet.
            is_avoiding = is_avoiding and not has_named_food
        elif is_avoiding and token not in fillers and not token.isdigit():
            # 'no egg fried rice': after the egg, 'fried rice' is wanted again.
            is_new_wish = has_named_food and previous not in LIST_WORDS and not is_allergen(token)
            # 'not spicy paneer': only the spice is unwanted.
            if is_new_wish or describes_quality:
                is_avoiding = False
            else:
                avoided.add(position)
                has_named_food = True
    return avoided
