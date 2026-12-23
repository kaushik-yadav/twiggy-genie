import pytest

from backend.errors import TwiggyError
from backend.models import Cart, Dish, User
from backend.services.allergens import normalise_allergens, untracked_allergens
from backend.services.policy import FoodLimits, combine_limits, find_food_blocks, find_label_gaps


def find_blocks(dish, diet, allergens):
    return find_food_blocks(dish, FoodLimits((diet,), tuple(allergens)))


def make_dish(name="Test Dish", veg_type="veg", jain_friendly=False, allergens=()):
    return Dish(
        id="D1",
        name=name,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        allergens=list(allergens),
    )


@pytest.mark.parametrize(
    ("diet", "veg_type", "jain_friendly", "allowed"),
    [
        ("veg", "veg", False, True),
        ("veg", "egg", False, False),
        ("veg", "nonveg", False, False),
        ("jain", "veg", True, True),
        ("jain", "veg", False, False),
        ("jain", "egg", True, False),
        ("eggetarian", "egg", False, True),
        ("eggetarian", "nonveg", False, False),
        ("nonveg", "nonveg", False, True),
        ("vegan", "veg", False, True),
        ("vegan", "egg", False, False),
    ],
)
def test_diet_rules(diet, veg_type, jain_friendly, allowed):
    dish = make_dish(veg_type=veg_type, jain_friendly=jain_friendly)
    assert (find_blocks(dish, diet, []) == []) is allowed


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        (["Peanuts"], ["peanut"]),
        (["tree nuts"], ["tree_nut"]),
        (["tree-nut"], ["tree_nut"]),
        (["nuts"], ["peanut", "tree_nut"]),
        (["nut allergy"], ["peanut", "tree_nut"]),
        (["Lactose", "MILK"], ["dairy"]),
        (["dairy products"], ["dairy"]),
        (["prawns"], ["shellfish"]),
        (["seafood"], ["fish", "shellfish"]),
        (["eggs"], ["egg"]),
        (["shell fish"], ["shellfish"]),
        (["shelfish"], ["shellfish"]),
        (["treenuts"], ["tree_nut"]),
        (["Kaju", "badam"], ["tree_nut"]),
        (["peanut butter"], ["peanut"]),
        (["glutenfree"], ["gluten"]),
        (["Dairy-free"], ["dairy"]),
        (["cow's milk"], ["dairy"]),
        (["allergic to fish"], ["fish"]),
        (["मूंगफली", "दूध"], ["dairy", "peanut"]),
        (["🥜"], ["peanut"]),
        (["fish and milk"], ["dairy", "fish"]),
        (["shell fish, eggs & treenuts"], ["egg", "shellfish", "tree_nut"]),
        (["I can't have soya"], ["soy"]),
        (["I don't have any allergies"], []),
        (["my son can’t eat peanuts"], ["peanut"]),
        (["", "  ", "none", "no allergies", "N/A", "no known allergies"], []),
        (["'peanut'"], ["peanut"]),
        (["allergic to 'peanuts'"], ["peanut"]),
        (["eggs!", '"milk"', "[soy]"], ["dairy", "egg", "soy"]),
        (["peanut … ", "eggs…", "peanut、milk"], ["dairy", "egg", "peanut"]),
        (["“egg”—dairy"], ["dairy", "egg"]),
        (["eggless"], ["egg"]),
        (["shell, fish"], ["fish", "shell"]),
        (["ｐｅａｎｕｔ", "🥜\ufe0f"], ["peanut"]),
        (["pea\u200bnut"], ["peanut"]),
    ],
)
def test_everyday_allergen_words(written, expected):
    assert normalise_allergens(written) == expected


@pytest.mark.parametrize("written", ["mustard", "sesame", "coconut", "🍓"])
def test_unknown_allergens_are_kept_and_reported(written):
    assert normalise_allergens([written]) == [written]
    assert untracked_allergens([written]) == [written]


def test_unknown_words_are_kept_next_to_known_ones():
    assert normalise_allergens(["milk and mustard"]) == ["dairy", "mustard"]


def test_label_blocks_dish():
    dish = make_dish(allergens=["peanut"])
    assert [block.code for block in find_blocks(dish, "veg", ["peanut"])] == ["ALLERGEN_CONFLICT"]


def test_dish_name_blocks_when_label_is_missing():
    fish_fry = make_dish("Fish Fry (Large)", veg_type="nonveg")
    assert find_blocks(fish_fry, "nonveg", ["fish"])
    assert untracked_allergens(["fish", "dairy"]) == ["fish"]


def test_name_check_uses_whole_words():
    assert find_blocks(make_dish("Veggie Bowl"), "veg", ["egg"]) == []


def test_name_check_needs_every_word_of_the_allergen():
    assert find_blocks(make_dish("Tree Top Salad"), "veg", ["tree_nut"]) == []


def test_an_allergen_emoji_does_not_block_every_dish():
    assert find_blocks(make_dish(), "veg", ["🍓"]) == []


def test_every_reason_is_reported():
    dish = make_dish(veg_type="nonveg", allergens=["egg", "gluten"])
    assert len(find_blocks(dish, "veg", ["egg", "gluten"])) == 3


@pytest.mark.parametrize("allergen", ["lemon", "lemons", "Lemons"])
def test_untracked_allergens_match_dish_names_in_any_form(allergen):
    allergens = normalise_allergens([allergen])
    assert find_blocks(make_dish("Lemon Rice (Large)"), "veg", allergens)


@pytest.mark.parametrize(
    ("allergen", "dish_name"),
    [
        ("chillies", "Chilli Paneer"),
        ("curries", "Coastal Fish Curry"),
        ("brownies", "Chocolate Brownie"),
    ],
)
def test_unusual_plurals_match_dish_names(allergen, dish_name):
    assert find_blocks(make_dish(dish_name), "nonveg", normalise_allergens([allergen]))


def test_vegan_excludes_dairy_and_admits_it_is_unverified():
    assert find_blocks(make_dish(allergens=["dairy"]), "vegan", [])
    assert "no vegan labels" in find_label_gaps(FoodLimits(("vegan",), ()))[0]


def test_limits_are_normalised_even_without_the_api_layer():
    user = User(diet="nonveg", allergens=["Peanuts"])
    cart = Cart(extra_diets=["veg"], extra_allergens=["dairy"])
    limits = combine_limits(user, cart, diets=["Jain"], allergens=["shell fish"])
    assert limits == FoodLimits(("jain", "veg"), ("dairy", "peanut", "shellfish"))


def test_unknown_diets_are_refused():
    with pytest.raises(TwiggyError):
        combine_limits(User(diet="veg", allergens=[]), None, diets=["keto"])
