from datetime import timedelta

import pytest

from backend.agent.cart_warnings import translate_warning
from backend.agent.dish_wishes import (
    drop_false_mild,
    drop_other_foods,
    find_dish_elsewhere,
    find_dishes_to_remove,
    find_fuller_name,
    find_missing_dish,
    find_spice_limit,
    is_same_dish,
)
from backend.agent.menu_words import find_missing_words, find_restaurants, names_a_price
from backend.agent.phrases import find_language
from backend.agent.replies import (
    asks_open_question,
    claims_options,
    is_vague,
    only_clears,
    only_points_back,
    points_at_choices,
    read_new_count,
)
from backend.models import utc_now
from backend.services.allergens import normalise_allergens
from backend.services.simulator import describe_arrival


def dish(name: str, spice: int = 1, quantity: int = 1, restaurant: str = "Tadka Cafe 73") -> dict:
    return {
        "dish_id": name,
        "name": name,
        "spice_level": spice,
        "quantity": quantity,
        "restaurant_name": restaurant,
    }


BUTTER = dish("Paneer Butter Masala (Large)", 1)
KADAI = dish("Kadai Paneer", 4, quantity=2)
DAL = dish("Dal Makhani", 0)


@pytest.mark.parametrize(
    ("message", "in_cart", "offered", "limit"),
    [
        ("swap the paneer for something less spicy", [BUTTER, DAL], [], 0),
        ("swap it for something less spicy", [KADAI], [], 3),
        ("swap the dal for something less spicy", [KADAI, DAL], [], -1),
        ("iska teekha thoda kam karo", [KADAI], [], 3),
        ("कम तीखा चाहिए", [KADAI], [], 3),
        ("kuch kam teekha dikhao", [DAL], [], 0),
        ("anything milder?", [KADAI], [KADAI, dish("Dabeli", 2)], 1),
        ("this is too spicy", [], [KADAI], 3),
        ("add a dosa, less spicy", [KADAI], [], None),
        ("a paneer dish, not too spicy", [KADAI], [], None),
        ("something less spicy", [], [], None),
        ("swap the paneer for something spicy", [BUTTER], [], None),
    ],
)
def test_less_spicy_is_a_number_below_the_dish_they_have(message, in_cart, offered, limit):
    assert find_spice_limit(message, in_cart, offered) == limit


@pytest.mark.parametrize(
    ("text", "spice", "limit", "kept"),
    [
        ("Here are some mild ideas.", 2, None, ""),
        ("Here are some mild ideas.", 1, None, "Here are some mild ideas."),
        ("Dal Makhani is a milder option.", 1, 0, ""),
        ("Dabeli is less spicy.", 3, 3, "Dabeli is less spicy."),
        ("Dabeli is mild.", 3, 3, ""),
        ("Over your limit. Here are mild ones.", 2, None, "Over your limit."),
        ("I found no mild paneer.", 2, None, "I found no mild paneer."),
        ("Yeh kam teekha hai.", 4, None, ""),
    ],
)
def test_a_dish_is_only_called_mild_when_it_is(text, spice, limit, kept):
    assert drop_false_mild(text, [dish("Dabeli", spice)], limit) == kept


@pytest.mark.parametrize(
    ("message", "removed"),
    [
        ("dal makhani hata do, kuch aur chatpata add karo", ["Dal Makhani"]),
        ("remove the dal and add chole", ["Dal Makhani"]),
        ("take out the dal from my cart", ["Dal Makhani"]),
        ("remove the dal, and take the kadai paneer out", ["Dal Makhani", "Kadai Paneer"]),
        # Two dishes have paneer in the name.
        ("remove the paneer", []),
        ("remove one kadai paneer", []),
        ("don't remove the dal", []),
        ("remove the dairy allergy, the dal is fine", []),
        ("remove the butter from the dal", []),
        ("dal se butter hata do", []),
        ("remove it", []),
    ],
)
def test_only_a_clearly_named_dish_is_removed(message, removed):
    found = find_dishes_to_remove(message, [BUTTER, KADAI, DAL])
    assert [line["name"] for line in found] == removed


def test_a_dish_from_elsewhere_is_only_found_by_its_full_name():
    other = dish("Masala Dosa (Large)", restaurant="Dosa Cafe 1")
    assert find_dish_elsewhere("also add a masala dosa", [other], "Tadka Cafe 73") == other
    assert find_dish_elsewhere("also add a masala chai", [other], "Tadka Cafe 73") is None
    here = dish("Masala Dosa")
    assert find_dish_elsewhere("also add a masala dosa", [other, here], "Tadka Cafe 73") is None


def test_questions_that_a_yes_cannot_answer():
    assert asks_open_question("I found nothing. What would you like to eat?")
    assert asks_open_question("Kya khana chahenge?")
    assert not asks_open_question("Shall I add it to your cart?")
    assert not asks_open_question("What a dish!")
    assert points_at_choices("Did you mean one of these?")
    assert not points_at_choices("Did you mean Dosa Cafe 1?")


def test_clearing_the_cart_is_all_that_was_asked():
    assert only_clears("nahi cancel kar do")
    assert not only_clears("start over with a pizza")


@pytest.mark.parametrize(
    ("words", "allergen"),
    [
        ("mussels", "shellfish"),
        ("calamari", "shellfish"),
        ("crawfish", "shellfish"),
        ("scallops", "shellfish"),
        ("verkadalai", "peanut"),
        ("albumen", "egg"),
        ("miso", "soy"),
        ("seitan", "gluten"),
        ("chestnuts", "tree_nut"),
        ("lehsun", "garlic"),
        ("til", "sesame"),
        ("ajinomoto", "msg"),
        ("sarson", "mustard"),
    ],
)
def test_rare_allergy_names_are_known(words, allergen):
    assert normalise_allergens([words]) == [allergen]


@pytest.mark.parametrize("word", ["chaat", "corner", "hakka", "kadai", "makhani", "custard"])
def test_menu_words_are_not_taken_for_an_allergy(word):
    assert normalise_allergens([word]) == [word]


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "about 5 minutes"),
        (130, "about 3 minutes"),
        (250, "about 1 minute."),
        (300, "was delivered"),
    ],
)
def test_tracking_tells_the_time_that_is_left(seconds, text):
    now = utc_now()
    assert text in describe_arrival(now - timedelta(seconds=seconds), None, now)
    assert "cancelled" in describe_arrival(now, now, now)


@pytest.mark.parametrize(
    "warning",
    [
        "The total of Rs 400 is above your usual budget of Rs 300.",
        "The total of Rs 400 is above the Rs 300 limit used in the search. "
        "Please check if that limit was for the whole order.",
        "The total is above Rs 2000, so you will be asked twice.",
        "Twiggy has no garlic labels. Please check with the restaurant.",
        "Twiggy has no garlic labels. Only Jain-friendly dishes are allowed, because they are "
        "made without it.",
        "Twiggy has no vegan labels. Showing vegetarian dishes without dairy; please check.",
    ],
)
def test_every_warning_has_a_translation(warning):
    assert translate_warning(warning, "english") == warning
    assert "hai" in translate_warning(warning, "hinglish")
    assert "है" in translate_warning(warning, "hindi")


def test_an_unknown_warning_is_never_lost():
    assert translate_warning("The kitchen is on fire.", "hinglish") == "The kitchen is on fire."


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("one dosa from Chaat Hub 1", ["chaat hub 1"]),
        ("chaat hub 1 se ek dosa", ["chaat hub 1"]),
        ("order from Spice House 7", []),
        ("a dosa from Chaat Hub 12", []),
    ],
)
def test_only_a_full_restaurant_name_counts(message, expected):
    assert find_restaurants(message) == expected


def test_finds_what_a_dish_is_missing():
    assert find_missing_words("egg fried rice please", "Schezwan Fried Rice") == {"egg"}
    assert find_missing_words("a masala dosa from Chaat Hub 1", "Masala Dosa (Large)") == set()


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("something nice", True),
        ("kuch accha khana chahiye", True),
        ("kuch accha khilao", True),
        ("I'm hungry, order me some food", True),
        ("hi, something nice please", True),
        ("bhai kuch accha sa khila do", True),
        ("hey give me something good", True),
        ("something spicy", False),
        ("something nice under 300", False),
        ("suggest something nice", False),
        ("surprise me", False),
        ("yes please", False),
    ],
)
def test_knows_a_wish_without_anything_to_search_on(message, expected):
    assert is_vague(message) == expected


def test_a_swap_does_not_want_the_same_dish():
    large, regular = {"name": "Chilli Paneer (Large)"}, {"name": "Chilli Paneer (Regular)"}
    assert is_same_dish("swap the paneer for something less spicy", regular, [large])
    assert not is_same_dish("make it less spicy", regular, [large])
    assert not is_same_dish("something less spicy", {"name": "Dal Makhani"}, [large])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "No chicken biryani fits, but choose from these North Indian chicken dishes.",
            "No chicken biryani fits.",
        ),
        ("Here are three chicken dishes.", ""),
        (
            "Rogan Josh from Dosa Co 25 is a rich pick.",
            "Rogan Josh from Dosa Co 25 is a rich pick.",
        ),
        ("These avoid peanuts and dairy.", "These avoid peanuts and dairy."),
        ("Prawn curry contains shellfish.", "Prawn curry contains shellfish."),
        ("Paneer biryani and dosa aren't here.", "Paneer biryani and dosa aren't here."),
    ],
)
def test_only_foods_on_the_cards_are_promised(text, expected):
    shown = [{"name": "Rogan Josh (Large)", "restaurant_name": "Dosa Co 25"}]
    assert drop_other_foods(text, shown) == expected


@pytest.mark.parametrize(
    "message",
    ["cancel kar do", "nahi, bas itna hi", "isko hata do", "paneer hata do", "order cancel karo",
     "thoda sasta dikhao", "aur sasta", "dono mangwa do", "yes order kar do"],
)  # fmt: skip
def test_short_hinglish_is_hinglish(message):
    assert find_language([message], "hinglish") == "hinglish"


@pytest.mark.parametrize("message", ["make it two", "do you have dosa", "remove the dal, please"])
def test_english_in_a_hinglish_chat_stays_english(message):
    assert find_language(["ek dosa mangwa do", message], "hinglish") == "english"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("under 300", True),
        ("teen sau tak", True),
        ("less than two hundred", True),
        ("not too expensive", False),
        ("two of these from Chaat Hub 1", False),
        ("a dosa from Spice Point 50", False),
    ],
)
def test_knows_when_a_price_was_named(message, expected):
    assert names_a_price([message]) == expected


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("make it two", True),
        ("the same again please", True),
        ("isko do kar do", True),
        ("two dosas", False),
        ("make it spicy", False),
    ],
)
def test_knows_a_message_that_only_points_back(message, expected):
    assert only_points_back(message) == expected


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("isko do kar do", 2),
        ("make it two", 2),
        ("teen kar do", 3),
        ("wait, make it 3", 3),
        ("दो कर दो", 2),
        ("isko kar do", None),
        ("order kar do", None),
        ("cancel kar do", None),
        ("haan kar do", None),
        ("make it spicy", None),
    ],
)
def test_reads_a_new_count(message, expected):
    assert read_new_count(message) == expected


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("remove the biryani", "biryani"),
        ("remove the dosa", ""),
        ("remove it, i want biryani", ""),
        ("hata do", ""),
    ],
)
def test_knows_when_the_dish_to_remove_is_not_there(message, expected):
    assert find_missing_dish(message, [{"name": "Masala Dosa (Large)"}]) == expected


@pytest.mark.parametrize(
    ("message", "dish", "expected"),
    [
        ("one mysore masala dosa", "Masala Dosa (Combo)", "Mysore Masala Dosa"),
        ("two mysore masala dosas", "Masala Dosa", "Mysore Masala Dosa"),
        ("one mysore masala dosa", "Mysore Masala Dosa (Large)", ""),
        ("one masala dosa", "Masala Dosa (Large)", ""),
        ("a mysore masala dosa and a masala dosa", "Masala Dosa", ""),
    ],
)
def test_a_longer_dish_name_is_another_dish(message, dish, expected):
    assert find_fuller_name(message, {"name": dish}) == expected


def test_an_offer_in_words_needs_cards():
    assert claims_options("I can offer a chicken kathi roll or butter chicken instead.")
    assert not claims_options("I can only help with food.")
