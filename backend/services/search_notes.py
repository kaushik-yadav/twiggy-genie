from backend.services.catalogue import SearchFilters, SearchResult
from backend.services.words import split_words

LIMIT_WORDS = {"under", "below", "within", "less"}
SPICE_WORDS = {"spicy", "mild"}
SIMILAR_NAMES_NOTE = (
    "Nothing matches this search. similar_restaurant_names lists restaurants with a close name. "
    "Ask the user if they meant one of them."
)


def write_search_note(result: SearchResult, filters: SearchFilters) -> str | None:
    """Tell the assistant which parts of the search text had no effect."""
    if result.similar_restaurant_names:
        notes = [SIMILAR_NAMES_NOTE]
    else:
        notes = [explain_missing_dish(result), explain_ignored_limits(result)]
    notes.append(explain_impossible_filters(result, filters))
    notes.append(explain_avoided_foods(result))
    notes.append(explain_only_dish(result))
    return " ".join(note for note in notes if note) or None


def explain_missing_dish(result: SearchResult) -> str | None:
    if result.unmatched_words:
        words = ", ".join(f"'{word}'" for word in result.unmatched_words)
        return (
            f"No dish in this city matches {words}. Check the spelling. If the user asked for "
            "that dish, say it is not available before offering another."
        )
    found_nothing = not result.restaurants and not result.left_out_dishes
    if result.meaning.menu_words and found_nothing:
        words = " ".join(result.meaning.menu_words)
        return f"No dish is called '{words}'. Search again with only the dish name."
    return None


def explain_impossible_filters(result: SearchResult, filters: SearchFilters) -> str | None:
    """An empty list alone would look as if the city had no food."""
    if result.restaurants:
        return None
    lowest, highest = filters.min_spice, filters.max_spice
    if lowest is not None and highest is not None and lowest > highest:
        return f"min_spice {lowest} is above max_spice {highest}, so no dish can fit both."
    if filters.query and not split_words(filters.query):
        return "The query has no words to search for. Send a dish, or leave it out."
    cuisines = ", ".join(result.cuisines_in_city)
    if filters.cuisine and set(result.left_out_dishes) <= {"other_cuisine"}:
        return f"No open restaurant here serves '{filters.cuisine}'. Cuisines here: {cuisines}."
    return None


def explain_ignored_limits(result: SearchResult) -> str | None:
    ignored = set(result.ignored_words)
    has_number = any(word.isdigit() for word in ignored)
    if ignored & SPICE_WORDS or (has_number and ignored & LIMIT_WORDS):
        return (
            "Price, time and spice words in the query have no effect. Use filters such as "
            "max_price, max_eta_minutes, min_spice and max_spice."
        )
    return None


def explain_only_dish(result: SearchResult) -> str | None:
    """Without this, three restaurants with the same dish look like three ideas."""
    if not result.only_dish:
        return None
    return (
        f"{result.only_dish} is the only dish that fits this search. All results are sizes of it. "
        "Say so, and name the diet, allergy or price that rules out the others."
    )


def explain_avoided_foods(result: SearchResult) -> str | None:
    """Without this, a dish blocked later because of the search text looks like a mistake."""
    if not result.avoided_foods:
        return None
    foods = ", ".join(food.replace("_", " ") for food in result.avoided_foods)
    return (
        f"The search text was read as 'avoid {foods}'. Over MCP this stays on like an "
        "allergy. If that is wrong, tell the user. remove_allergy takes it back."
    )
