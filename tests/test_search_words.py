import json
from pathlib import Path

import pytest

from backend.services.allergens import normalise_allergens
from backend.services.search_words import read_query
from backend.services.words import split_words

DATA_FOLDER = Path(__file__).parent.parent / "backend" / "data"


def load_rows(name):
    return json.loads((DATA_FOLDER / name).read_text(encoding="utf-8"))


DISH_NAMES = [dish["name"] for dish in load_rows("dishes.json")]
CUISINES = [restaurant["cuisine"] for restaurant in load_rows("restaurants.json")]
VOCABULARY = set(split_words(" ".join(DISH_NAMES + CUISINES)))
INTENT_TEXTS = {intent["text"] for intent in load_rows("intents.json")}


def read(query):
    meaning = read_query(query, VOCABULARY)
    return meaning.menu_words, normalise_allergens(meaning.avoid)


@pytest.mark.parametrize(
    ("query", "wanted", "avoided"),
    [
        ("peanut free", [], ["peanut"]),
        ("gluten free dessert", ["dessert"], ["gluten"]),
        ("tree nut free dessert", ["dessert"], ["tree_nut"]),
        ("egg, soy and dairy free", [], ["dairy", "egg", "soy"]),
        ("eggless brownie", ["brownie"], ["egg"]),
        ("I am allergic to peanuts", [], ["peanut"]),
        ("chicken biryani allergic to peanuts", ["chicken", "biryani"], ["peanut"]),
        ("nut allergy chicken biryani", ["chicken", "biryani"], ["peanut", "tree_nut"]),
        ("allergies: peanuts, soy", [], ["peanut", "soy"]),
        ("no 'peanuts'", [], ["peanut"]),
        ("no dishes with peanuts", [], ["peanut"]),
        ("don't want eggs", [], ["egg"]),
        ("no eggs, chicken biryani", ["chicken", "biryani"], ["egg"]),
        ("no nuts, eggs, dairy", [], ["dairy", "egg", "peanut", "tree_nut"]),
        ("no egg fried rice", ["fried", "rice"], ["egg"]),
        ("no chicken but paneer", ["paneer"], ["chicken"]),
        ("paneer without chiken", ["paneer"], ["chicken"]),
        ("chikki without penuts", ["chikki"], ["peanut"]),
        ("mustard allergy", [], ["mustard"]),
        ("bina paneer", [], ["dairy"]),
        ("paneer ke bina", [], ["dairy"]),
        ("chicken mat dena", [], ["chicken"]),
        ("paneer nahi chahiye", [], ["dairy"]),
        ("biryani for free", ["biryani"], []),
        ("no peanuts or butter", [], ["dairy", "peanut"]),
        ("no peanuts, butter", [], ["dairy", "peanut"]),
        ("no peanuts no butter", [], ["dairy", "peanut"]),
        ("butter and peanut free", [], ["dairy", "peanut"]),
        ("no cashews or nuts", [], ["peanut", "tree_nut"]),
        ("no peanut butter", [], ["peanut"]),
        ("skip the peanuts", [], ["peanut"]),
        ("biryani, leave out paneer", ["biryani"], ["dairy"]),
        ("no दूध", [], ["dairy"]),
        ("chikki without मूंगफली", ["chikki"], ["peanut"]),
        ("मूंगफली नहीं", [], ["peanut"]),
        ("पनीर के बिना", [], ["dairy"]),
        ("biryani without 🥜", ["biryani"], ["peanut"]),
        ("no 🍓", [], ["🍓"]),
        ("no peanuts & butter", [], ["dairy", "peanut"]),
        ("no cashews/nuts", [], ["peanut", "tree_nut"]),
        ("w/o eggs", [], ["egg"]),
        ("minus eggs", [], ["egg"]),
        ("not spicy or peanuts", [], ["peanut"]),
        ("gluten, dairy free biryani", ["biryani"], ["dairy", "gluten"]),
        ("chilli paneer, soy free", ["chilli", "paneer"], ["soy"]),
        ("no nuts, eggs or mushrooms", [], ["egg", "mushroom", "peanut", "tree_nut"]),
        ("not more than 300", [], []),
        ("not spicy paneer", ["paneer"], []),
        ("not too spicy chicken biryani", ["chicken", "biryani"], []),
        ("not more than 300 biryani", ["biryani"], []),
        ("no more than 30 minutes dosa", ["dosa"], []),
        ("no spicy food or nuts", [], ["peanut", "tree_nut"]),
        ("no more peanuts", [], ["peanut"]),
    ],
)
def test_wanted_and_avoided_food(query, wanted, avoided):
    assert read(query) == (wanted, avoided)


@pytest.mark.parametrize("query", ["no non veg", "without meat", "veg wala", "no onion veg"])
def test_wording_for_vegetarian(query):
    assert read_query(query, VOCABULARY).diets == ["veg"]


@pytest.mark.parametrize(
    "query", ["non-vegetarian food", "not too spicy", "no onion no garlic", "something spicy 🌶️"]
)
def test_ordinary_words_do_not_empty_the_results(query):
    meaning = read_query(query, VOCABULARY)
    assert meaning.menu_words == []
    assert not meaning.names_something_unknown


@pytest.mark.parametrize("first", ["peanuts", "eggs", "soy", "wheat", "tree nuts"])
@pytest.mark.parametrize("second", ["butter", "nuts", "milk", "shell fish", "eggs"])
@pytest.mark.parametrize(
    "wording",
    [
        "no {} or {}",
        "no {} & {}",
        "no {}/{}",
        "no {} - {}",
        "no {} ({})",
        "no {}, any {}",
        "no {} no {}",
        "without {} and {}",
        "w/o {} or {}",
        "{} and {} free",
        "{}, {} free",
        "allergic to {}, {}",
        "{} and {} allergy",
        "not spicy or {} or {}",
        "no {}, {} or mushrooms",
        "{} aur {} nahi",
    ],
)
def test_two_avoided_foods_are_both_avoided(first, second, wording):
    both = set(normalise_allergens([first])) | set(normalise_allergens([second]))
    found = set(read(wording.format(first, second))[1])
    assert both <= found <= both | {"mushroom"}


def test_an_unknown_hindi_dish_finds_nothing():
    assert read_query("something पिज़्ज़ा", VOCABULARY).names_something_unknown


def test_only_unclear_intents_name_something_unknown():
    unclear = set()
    for text in INTENT_TEXTS:
        meaning = read_query(text, VOCABULARY)
        if not meaning.menu_words and meaning.names_something_unknown:
            unclear.add(text)
    assert unclear == {"make it two", "order from Spice House 7, whatever they recommend"}
