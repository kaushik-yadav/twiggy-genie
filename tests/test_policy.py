import pytest

from backend.models import Dish
from backend.services.policy import find_blocks, normalise_allergens, untracked_allergens


def make_dish(name="Test Dish", veg_type="veg", jain_friendly=False, allergens=()):
    return Dish(
        name=name, veg_type=veg_type, jain_friendly=jain_friendly, allergens=list(allergens)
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
        (["", "  "], []),
        (["mustard"], ["mustard"]),
    ],
)
def test_everyday_allergen_words(written, expected):
    assert normalise_allergens(written) == expected


def test_label_blocks_dish():
    dish = make_dish(allergens=["peanut"])
    assert [block.code for block in find_blocks(dish, "veg", ["peanut"])] == ["ALLERGEN_CONFLICT"]


def test_dish_name_blocks_when_label_is_missing():
    fish_fry = make_dish("Fish Fry (Large)", veg_type="nonveg")
    assert find_blocks(fish_fry, "nonveg", ["fish"])
    assert untracked_allergens(["fish", "dairy"]) == ["fish"]


def test_name_check_uses_whole_words():
    assert find_blocks(make_dish("Veggie Bowl"), "veg", ["egg"]) == []


def test_every_reason_is_reported():
    dish = make_dish(veg_type="nonveg", allergens=["egg", "gluten"])
    assert len(find_blocks(dish, "veg", ["egg", "gluten"])) == 3
