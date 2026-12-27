import pytest

from backend.errors import TwiggyError
from backend.models import Cart, Dish, User
from backend.services.allergens import (
    find_allergens,
    find_missed_allergies,
    find_named_allergies,
    normalise_allergens,
    untracked_allergens,
)
from backend.services.policy import (
    FoodLimits,
    combine_limits,
    find_food_blocks,
    find_label_gaps,
    normalise_diet,
)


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
        (["shelfish"], ["shelfish", "shellfish"]),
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
        (["diary"], ["dairy"]),
        (["panir", "lactos", "dudh"], ["dairy"]),
        (["omelette"], ["egg"]),
        (["डेयरी", "अखरोट", "सोयाबीन"], ["dairy", "soy", "tree_nut"]),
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


@pytest.mark.parametrize(
    ("text", "already_avoided", "expected"),
    [
        ("cashews, I'm allergic, no egg", ["egg"], ["tree_nut"]),
        ("coeliac, no eggs please", ["egg"], ["gluten"]),
        ("peanuts, I'm allergic", ["m"], ["peanut"]),
        ("mujhe peanut se allergy hai", ["se"], ["peanut"]),
        ("मुझे मूंगफली से एलर्जी है", [], ["peanut"]),
        ("paneer tikka, allergic to peanuts", ["peanut"], []),
        ("no allergies, paneer tikka", [], []),
        ("no known allergies, paneer tikka", [], []),
        ("paneer tikka", [], []),
    ],
)
def test_allergies_the_search_reader_misses(text, already_avoided, expected):
    assert find_missed_allergies(text, already_avoided, ["paneer", "tikka"]) == expected


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("glutin", ["gluten", "glutin"]),
        ("prwan", ["prwan", "shellfish"]),
        ("daily", ["daily", "dairy"]),
        # As close to salmon as to almond, so both are avoided.
        ("almon", ["almon", "fish", "tree_nut"]),
        ("bread", ["gluten"]),
        ("salmon", ["fish"]),
        ("mustard", ["mustard"]),
        ("chaat", ["chaat"]),
        ("pasta", ["pasta"]),
        ("salty", ["salty"]),
        ("bored", ["bored"]),
        ("read", ["read"]),
        ("bitter", ["bitter"]),
        ("anaphylactic to shellfish", ["shellfish"]),
    ],
)
def test_a_misspelled_allergy_only_adds_protection(word, expected):
    assert normalise_allergens([word]) == expected


def test_label_blocks_dish():
    dish = make_dish(allergens=["peanut"])
    assert [block.code for block in find_blocks(dish, "veg", ["peanut"])] == ["ALLERGEN_CONFLICT"]


def test_dish_name_blocks_when_label_is_missing():
    fish_fry = make_dish("Fish Fry (Large)", veg_type="nonveg")
    assert find_blocks(fish_fry, "nonveg", ["fish"])
    assert untracked_allergens(["fish", "dairy"]) == ["fish"]


def test_meat_can_be_avoided_like_an_allergen():
    assert find_blocks(make_dish("Rogan Josh", veg_type="nonveg"), "nonveg", ["meat"])
    assert find_blocks(make_dish("Dal"), "nonveg", ["meat"]) == []
    assert untracked_allergens(["meat"]) == []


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


@pytest.mark.parametrize("written", ["non-veg", "non veg", "nonveg", "Non-Vegetarian food"])
def test_avoiding_non_veg_blocks_meat_and_not_vegetables(written):
    assert "meat" in normalise_allergens([written])
    assert "veg" not in normalise_allergens([written])


def test_pure_veg_sent_as_an_allergen_blocks_meat_and_egg():
    assert normalise_allergens(["pure veg"]) == ["egg", "meat"]


def test_no_dietary_restrictions_is_not_an_allergy():
    assert normalise_allergens(["no dietary restrictions"]) == []


@pytest.mark.parametrize(("written", "diet"), [("pure vegetarian", "veg"), ("Jain veg", "jain")])
def test_other_ways_to_write_a_diet(written, diet):
    assert normalise_diet(written) == diet


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I am allergic to peanuts", ["peanut"]),
        ("paneer please, allergic to peanuts and soy", ["peanut", "soy"]),
        ("allergic to peanuts but want paneer", ["peanut"]),
        ("allergy to milk. egg biryani", ["dairy"]),
        ("no im allergic to peanuts", ["peanut"]),
        ("no i am allergic to eggs", ["egg"]),
        ("I am not allergic to peanuts", []),
        ("not really allergic to peanuts", []),
        ("no longer allergic to peanuts", []),
        ("allergic to homework", []),
        ("a peanut chikki", []),
    ],
)
def test_allergic_to_is_read_in_code(text, expected):
    assert find_named_allergies(text) == expected


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("It's not an intolerance, I'm allergic to dairy", ["dairy"]),
        ("I'm not lactose intolerant, but I am allergic to peanuts", ["peanut"]),
        ("I'm not lactose intolerant but I am allergic to peanuts", ["peanut"]),
        ("not allergic to soy and I'm allergic to eggs", ["egg"]),
        ("I'm not lactose intolerant", []),
        ("I'm not allergic to peanuts, show me dosas", []),
    ],
)
def test_denying_one_allergy_keeps_the_others(text, named):
    assert find_named_allergies(text) == named
    assert find_missed_allergies(text, [], []) == named


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("pinuts", "peanut"), ("pnut", "peanut"), ("peenuts", "peanut"), ("penuts", "peanut"),
        ("egs", "egg"), ("eg", "egg"), ("eggz", "egg"), ("dary", "dairy"), ("mlik", "dairy"),
        ("cheez", "dairy"), ("ghii", "dairy"), ("dahee", "dairy"), ("weat", "gluten"),
        ("gluton", "gluten"), ("cashu", "tree_nut"), ("almods", "tree_nut"), ("pran", "shellfish"),
        ("shirmp", "shellfish"), ("tofoo", "soy"), ("fihs", "fish"),
    ],
)  # fmt: skip
def test_misspelled_allergies_block_the_real_food(written, expected):
    assert expected in normalise_allergens([written])
    # The user hears how the word was read.
    warning = find_label_gaps(FoodLimits((), tuple(normalise_allergens([written]))))[0]
    assert f"'{written}' was read as" in warning


@pytest.mark.parametrize("food", ["mango", "curry", "chana", "peach", "kiwi", "beef", "rice"])
def test_other_foods_are_not_read_as_a_typo(food):
    assert normalise_allergens([food]) == [food]


def test_a_message_is_read_more_strictly_than_a_list_of_foods():
    assert find_allergens("any plain cheap meal, mlik") == []
    assert find_allergens("no peanuts and no milk") == ["dairy", "peanut"]


def test_mutton_blocks_a_dish_made_with_it():
    for allergen in ("mutton", "lamb"):
        assert find_blocks(make_dish("Rogan Josh (Large)"), "nonveg", [allergen])
        assert not find_blocks(make_dish("Butter Chicken"), "nonveg", [allergen])


FOODS = "kaddu milet lauki halwa pizza burger salad tamato sushi poha bhindi karela papad jalebi"


@pytest.mark.parametrize("food", FOODS.split())
def test_everyday_foods_are_not_read_as_an_allergen(food):
    assert normalise_allergens([food]) == [food]


@pytest.mark.parametrize(
    ("message", "allergens"),
    [
        ("one dosa and a coke", []),
        ("one masala dosa and a poem about rain", []),
        ("no eggs and a dosa", ["egg"]),
        ("no anda please", ["egg"]),
        ("allergic to shell fish", ["shellfish"]),
    ],
)
def test_and_a_is_not_the_hindi_word_for_egg(message, allergens):
    assert find_allergens(message) == allergens
