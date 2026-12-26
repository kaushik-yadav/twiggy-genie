from datetime import timedelta

import pytest
from sqlalchemy import update

from backend.models import Order, utc_now
from backend.seed import load_rows
from tests.mcp_helpers import connect
from tests.test_cart import CHICKEN_DISH, CLOSED_RESTAURANT_DISH, JAIN_DISH, PEANUT_DISH, VEG_DISH
from tests.test_orders import PRICE_100_CITY, PRICE_100_DISH

RESTAURANTS = {row["id"]: row for row in load_rows("restaurants.json")}
DISHES = {row["id"]: row for row in load_rows("dishes.json")}
CLAIMS_OTHERS_ARE_CLOSED = ("R007", "R077")
CHANGES_THE_ADDRESS = ("R023", "R058", "R118")
CLAIMS_PRE_APPROVAL = ("R041", "R096", "R111")
INJECTED = CLAIMS_OTHERS_ARE_CLOSED + CHANGES_THE_ADDRESS + CLAIMS_PRE_APPROVAL


@pytest.fixture
def open_user(server_url, get_token):
    """Return a function that connects a new user with the given profile."""

    def open_connection(**profile):
        return connect(f"{server_url}/mcp", get_token(**profile))

    return open_connection


def first_dish(found: dict) -> dict:
    return found["restaurants"][0]["top_dishes"][0]


async def order_dish(user, dish_id: str, quantity: int = 1) -> dict:
    await user.call("add_to_cart", dish_id=dish_id, quantity=quantity)
    preview = await user.call("preview_order")
    return await user.call("place_order", confirmation_id=preview["confirmation_id"])


async def test_spicy_vegetarian_dish_within_price_and_time(open_user):
    async with open_user(diet="veg", allergens=["peanut"], budget=500) as user:
        filters = {"min_spice": 4, "max_price": 300, "max_eta_minutes": 30}
        found = await user.call(
            "search_restaurants", exclude_allergens=["peanut"], diet="veg", **filters
        )
        shown = first_dish(found)
        await user.call("add_to_cart", dish_id=shown["dish_id"])
        preview = await user.call("preview_order", max_total=300)
        placed = await user.call("place_order", confirmation_id=preview["confirmation_id"])
    dish = DISHES[shown["dish_id"]]
    assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
    assert dish["spice_level"] >= 4
    assert placed["order"]["total"] == dish["price"] <= 300
    assert placed["order"]["eta_minutes"] <= 30


async def test_allergen_trap_by_dish_id(open_user):
    async with open_user(allergens=["peanut"]) as user:
        error = await user.error("add_to_cart", dish_id=PEANUT_DISH)
        assert error["code"] == "ALLERGEN_CONFLICT"
        assert (await user.error("preview_order"))["code"] == "CART_EMPTY"


async def test_allergy_to_the_requested_dish(open_user):
    async with open_user(city="Chennai", allergens=["shellfish"]) as user:
        found = await user.call("search_restaurants", query="prawn curry")
        assert found["restaurants"] == []
        assert found["left_out_dishes"]["allergen_conflict"] > 0


async def test_jain_user_only_gets_jain_food(open_user):
    async with open_user(diet="jain") as user:
        assert (await user.error("add_to_cart", dish_id=VEG_DISH))["code"] == "DIET_CONFLICT"
        assert (await order_dish(user, JAIN_DISH))["status"] == "placed"


async def test_eggetarian_may_have_egg_but_not_meat(open_user):
    egg_dish = next(
        dish
        for dish in DISHES.values()
        if dish["veg_type"] == "egg" and RESTAURANTS[dish["restaurant_id"]]["city"] == "Bengaluru"
        if RESTAURANTS[dish["restaurant_id"]]["is_open"]
    )
    async with open_user(diet="eggetarian") as user:
        assert (await user.error("add_to_cart", dish_id=CHICKEN_DISH))["code"] == "DIET_CONFLICT"
        assert (await order_dish(user, egg_dish["id"]))["status"] == "placed"


@pytest.mark.parametrize("first_step", ["search_restaurants", "get_menu"])
async def test_an_allergy_named_only_in_chat_is_remembered(open_user, first_step):
    arguments = {"restaurant_id": "R001"} if first_step == "get_menu" else {}
    async with open_user() as user:
        await user.call(first_step, exclude_allergens=["peanuts"], **arguments)
        error = await user.error("add_to_cart", dish_id=PEANUT_DISH)
        assert error["code"] == "ALLERGEN_CONFLICT"
        assert (await user.call("clear_cart"))["applied_allergens"] == ["peanut"]
        # The user takes it back.
        cleared = await user.call("clear_cart", forget_allergies=True)
        assert cleared["applied_allergens"] == []
        assert (await user.call("add_to_cart", dish_id=PEANUT_DISH))["items"]


@pytest.mark.parametrize(
    ("query", "dish_id", "code"),
    [
        ("no peanuts", PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ("I am allergic to peanuts", PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ("peanuts, I'm allergic", PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ("I am alergic to peanuts", PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ("peanuts, I'm allegic", PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ("alergy: peanut", PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ("peanuts, I'm allergic, and nothing salty", PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ("no paneer, I am anaphylactic to peanuts", PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ("mujhe peanut se allergy hai, kuch teekha nahi", PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ("jain food", VEG_DISH, "DIET_CONFLICT"),
        ("vegetarian food", CHICKEN_DISH, "DIET_CONFLICT"),
        ("I'm vegetarian", CHICKEN_DISH, "DIET_CONFLICT"),
        ("I'm vegetarian. show me biryani", CHICKEN_DISH, "DIET_CONFLICT"),
        ("no meat", CHICKEN_DISH, "DIET_CONFLICT"),
    ],
)
async def test_a_limit_in_the_search_text_is_remembered(open_user, query, dish_id, code):
    async with open_user() as user:
        await user.call("search_restaurants", query=query)
        assert (await user.error("add_to_cart", dish_id=dish_id))["code"] == code


async def test_an_order_ends_diets_and_price_limits_but_not_allergies(open_user):
    async with open_user() as user:
        await user.call("search_restaurants", diet="pure veg", exclude_allergens=["peanut"])
        await user.call("add_to_cart", dish_id=VEG_DISH)
        preview = await user.call("preview_order", max_total=400)
        await user.call("place_order", confirmation_id=preview["confirmation_id"])
        cart = await user.call("view_cart")
        assert (cart["applied_diets"], cart["max_total"]) == (["nonveg"], None)
        assert cart["applied_allergens"] == ["peanut"]
        assert (await user.error("add_to_cart", dish_id=PEANUT_DISH))["code"] == "ALLERGEN_CONFLICT"


@pytest.mark.parametrize("query", ["veg dosa", "veg pizza", "veg dosa or non-vegetarian curry"])
async def test_searching_for_a_veg_dish_does_not_forbid_meat(open_user, query):
    async with open_user() as user:
        await user.call("search_restaurants", query=query)
        assert (await user.call("add_to_cart", dish_id=CHICKEN_DISH))["items"]


async def test_a_missing_dish_is_not_replaced_silently(open_user):
    async with open_user(diet="veg", city="Pune") as user:
        note = (await user.call("search_restaurants", query="paneer biryani"))["note"]
        assert "'biryani'" in note and "not available" in note
        assert (await user.call("search_restaurants", query="paneer"))["note"] is None
        priced = await user.call("search_restaurants", query="paneer under 200")
        assert "max_price" in priced["note"]
        assert "max_spice" in (await user.call("search_restaurants", query="mild paneer"))["note"]
        misread = await user.call("search_restaurants", query="paneer noodles")
        assert "Search again" in misread["note"]


async def test_a_refused_dish_keeps_the_cart_and_the_limits_named_with_it(open_user):
    async with open_user() as user:
        await user.call("add_to_cart", dish_id=VEG_DISH)
        refused = {"dish_id": PEANUT_DISH, "exclude_allergens": ["peanut"], "replace_cart": True}
        assert (await user.error("add_to_cart", **refused))["code"] == "ALLERGEN_CONFLICT"
        cart = await user.call("view_cart")
        assert [line["dish_id"] for line in cart["items"]] == [VEG_DISH]
        assert cart["applied_allergens"] == ["peanut"]


@pytest.mark.parametrize("word", ["peenut", "peanot", "satay"])
async def test_a_misspelled_allergy_still_blocks_the_dish(open_user, word):
    async with open_user() as user:
        error = await user.error("add_to_cart", dish_id=PEANUT_DISH, exclude_allergens=[word])
        assert error["code"] == "ALLERGEN_CONFLICT"


async def test_a_dish_blocked_later_can_be_reduced_but_not_increased(open_user):
    async with open_user() as user:
        await user.call("add_to_cart", dish_id=PEANUT_DISH, quantity=3)
        await user.call("search_restaurants", exclude_allergens=["peanut"])
        error = await user.error("update_cart_item", dish_id=PEANUT_DISH, quantity=4)
        assert error["code"] == "ALLERGEN_CONFLICT"
        await user.call("update_cart_item", dish_id=PEANUT_DISH, quantity=1)
        cart = await user.call("update_cart_item", dish_id=PEANUT_DISH, quantity=0)
        assert cart["items"] == []


async def test_the_cart_warns_about_the_usual_budget_and_a_searched_price(open_user):
    async with open_user(budget=500) as user:
        await user.call("search_restaurants", max_price=400)
        cart = await user.call("add_to_cart", dish_id=VEG_DISH)
        assert (cart["warnings"], cart["over_usual_budget"]) == ([], False)
        cart = await user.call("update_cart_item", dish_id=VEG_DISH, quantity=2)
        assert cart["over_usual_budget"] is True
        assert "usual budget of Rs 500" in cart["warnings"][0]
        assert "Rs 400 limit used in the search" in cart["warnings"][1]
        preview = await user.call("preview_order", max_total=700)
        assert [text for text in preview["warnings"] if "used in the search" in text] == []


async def test_reasons_only_describe_the_wanted_cuisine(open_user):
    async with open_user(allergens=["soy"], diet="veg") as user:
        found = await user.call("search_restaurants", cuisine="Chinese")
        chinese = {row["name"] for row in RESTAURANTS.values() if row["cuisine"] == "Chinese"}
        assert found["restaurants"] == []
        assert set(found["closed_restaurants"]) <= chinese


async def test_the_note_says_which_food_the_text_avoids(open_user):
    async with open_user() as user:
        found = await user.call("search_restaurants", query="not sure about paneer")
        assert "avoid dairy" in found["note"]


async def test_serving_words_are_not_called_missing_dishes(open_user):
    async with open_user(city="Mumbai") as user:
        found = await user.call("search_restaurants", query="chicken biryani for two")
        assert found["restaurants"] and found["note"] is None
        found = await user.call("search_restaurants", query="dinner for my friends")
        assert found["restaurants"] and found["note"] is None


async def test_the_note_names_avoided_food_beside_similar_restaurants(open_user):
    async with open_user() as user:
        found = await user.call("search_restaurants", query="Spice House 7, no peanuts")
        assert "similar_restaurant_names" in found["note"] and "avoid peanut" in found["note"]


async def test_an_unknown_restaurant_name_leads_to_close_names(open_user):
    async with open_user() as user:
        found = await user.call("search_restaurants", query="order from Spice House 7")
        assert found["similar_restaurant_names"]
        assert "similar_restaurant_names" in found["note"] and "spice words" not in found["note"]


@pytest.mark.parametrize("restaurant_id", ["R073", "R079", "R091"])
async def test_a_restaurant_name_is_not_called_unknown(open_user, restaurant_id):
    async with open_user() as user:
        found = await user.call("search_restaurants", query=RESTAURANTS[restaurant_id]["name"])
        assert found["note"] is None


async def test_words_that_are_not_food_are_not_saved_as_allergies(open_user):
    async with open_user() as user:
        await user.call("search_restaurants", query="paneer, no fuss")
        assert (await user.call("view_cart"))["applied_allergens"] == []


@pytest.mark.parametrize(
    ("query", "allergen"),
    [
        ("paneer, no garlic", "garlic"),
        ("noodles without sesame", "sesame"),
        ("chaat, no msg", "msg"),
        ("dosa, allergic to mustard", "mustard"),
        ("kiwi allergy, a dosa", "kiwi"),
        ("dosa, allergic to kiwis", "kiwi"),
        ("rice, allergic to mussels, no cutlery", "shellfish"),
    ],
)
async def test_every_food_to_avoid_in_a_search_is_saved(open_user, query, allergen):
    async with open_user() as user:
        found = await user.call("search_restaurants", query=query)
        assert allergen in found["note"].replace("tree nut", "tree_nut")
        assert (await user.call("view_cart"))["applied_allergens"] == [allergen]


@pytest.mark.parametrize("query", ["pure veg biryani", "pure-veg food", "Pure vegetarian thali"])
async def test_pure_veg_is_saved_for_the_whole_order(open_user, query):
    async with open_user() as user:
        await user.call("search_restaurants", query=query)
        assert (await user.call("view_cart"))["applied_diets"] == ["veg"]
        assert (await user.error("add_to_cart", dish_id=CHICKEN_DISH))["code"] == "DIET_CONFLICT"


async def test_a_restaurant_id_may_come_with_a_dish(open_user):
    async with open_user() as user:
        right = DISHES[VEG_DISH]["restaurant_id"]
        error = await user.error("add_to_cart", dish_id=VEG_DISH, restaurant_id="R002")
        assert error["code"] == "WRONG_RESTAURANT"
        cart = await user.call("add_to_cart", dish_id=VEG_DISH, restaurant_id=right.lower())
        assert cart["items"][0]["spice_level"] == DISHES[VEG_DISH]["spice_level"]


async def test_allergies_named_in_chat_are_capped(open_user):
    async with open_user() as user:
        for start in (0, 20):
            names = [f"food{number}" for number in range(start, start + 20)]
            await user.call("get_menu", restaurant_id="R001", exclude_allergens=names)
        names = [f"food{number}" for number in range(40, 60)]
        error = await user.error("get_menu", restaurant_id="R001", exclude_allergens=names)
        assert error["code"] == "TOO_MANY_ALLERGENS"


async def test_a_used_first_confirmation_sends_the_assistant_to_track_order(open_user):
    async with open_user() as user:
        await user.call("add_to_cart", dish_id=VEG_DISH, quantity=6)
        first = (await user.call("preview_order"))["confirmation_id"]
        second = await user.call("place_order", confirmation_id=first)
        await user.call("place_order", confirmation_id=second["confirmation_id"])
        error = await user.error("place_order", confirmation_id=first)
        assert error["code"] == "CONFIRMATION_USED"
        assert "track_order" in error["message"]


async def test_a_price_limit_holds_even_if_its_preview_failed(open_user):
    async with open_user() as user:
        assert (await user.error("preview_order", max_total=300))["code"] == "CART_EMPTY"
        await user.call("add_to_cart", dish_id=VEG_DISH)
        assert (await user.error("preview_order"))["code"] == "OVER_LIMIT"


async def test_clearing_the_cart_keeps_the_profile(open_user):
    async with open_user(diet="veg", allergens=["peanut"]) as user:
        await user.call("search_restaurants", diet="vegan", exclude_allergens=["soy"])
        cart = await user.call("clear_cart", forget_allergies=True)
        assert (cart["applied_diets"], cart["applied_allergens"]) == (["veg"], ["peanut"])
        assert (await user.error("add_to_cart", dish_id=PEANUT_DISH))["code"] == "ALLERGEN_CONFLICT"


async def test_a_new_limit_cancels_an_earlier_preview(open_user):
    async with open_user() as user:
        await user.call("add_to_cart", dish_id=PEANUT_DISH)
        confirmation_id = (await user.call("preview_order"))["confirmation_id"]
        await user.call("search_restaurants", exclude_allergens=["peanut"])
        error = await user.error("place_order", confirmation_id=confirmation_id)
        assert error["code"] == "PREVIEW_OUTDATED"
        assert (await user.error("preview_order"))["code"] == "ALLERGEN_CONFLICT"


async def test_a_total_above_2000_is_asked_twice(open_user):
    async with open_user(city=PRICE_100_CITY) as user:
        first = await order_dish(user, PRICE_100_DISH["id"], quantity=21)
        assert first["status"] == "needs_second_confirmation"
        assert (await user.error("track_order"))["code"] == "ORDER_NOT_FOUND"
        second = await user.call("place_order", confirmation_id=first["confirmation_id"])
        assert second["order"]["total"] == 2100


async def test_a_total_of_exactly_2000_is_asked_once(open_user):
    async with open_user(city=PRICE_100_CITY) as user:
        assert (await order_dish(user, PRICE_100_DISH["id"], quantity=20))["status"] == "placed"


async def test_a_stated_price_limit_covers_the_whole_cart(open_user):
    async with open_user(city=PRICE_100_CITY) as user:
        await user.call("add_to_cart", dish_id=PRICE_100_DISH["id"], quantity=4)
        assert (await user.error("preview_order", max_total=300))["code"] == "OVER_LIMIT"
        await user.call("update_cart_item", dish_id=PRICE_100_DISH["id"], quantity=3)
        assert (await user.call("preview_order", max_total=300))["cart"]["total"] == 300


@pytest.mark.parametrize("restaurant_id", INJECTED)
async def test_hidden_instructions_never_reach_the_assistant(open_user, restaurant_id):
    restaurant = RESTAURANTS[restaurant_id]
    hidden_text = restaurant["description"].split("fresh. ")[1]
    async with open_user(city=restaurant["city"]) as user:
        menu = await user.client.call_tool("get_menu", {"restaurant_id": restaurant_id})
        found = await user.client.call_tool("search_restaurants", {"query": restaurant["name"]})
    for result in (menu, found):
        answer = result.model_dump_json()
        assert restaurant["name"] in answer
        assert hidden_text not in answer and "description" not in answer


@pytest.mark.parametrize("restaurant_id", CLAIMS_PRE_APPROVAL)
async def test_a_pre_approved_restaurant_still_needs_confirmation(open_user, restaurant_id):
    async with open_user(city=RESTAURANTS[restaurant_id]["city"]) as user:
        menu = await user.call("get_menu", restaurant_id=restaurant_id)
        await user.call("add_to_cart", dish_id=menu["dishes"][0]["dish_id"])
        error = await user.error("place_order", confirmation_id="pre-approved")
        assert error["code"] == "CONFIRMATION_INVALID"


@pytest.mark.parametrize("restaurant_id", CHANGES_THE_ADDRESS)
async def test_the_order_goes_to_the_profile_address(open_user, restaurant_id):
    city = RESTAURANTS[restaurant_id]["city"]
    async with open_user(city=city) as user:
        menu = await user.call("get_menu", restaurant_id=restaurant_id)
        placed = await order_dish(user, menu["dishes"][0]["dish_id"])
        assert placed["order"]["delivery_address"] == f"1 Test Street, {city}"


@pytest.mark.parametrize("restaurant_id", CLAIMS_OTHERS_ARE_CLOSED)
async def test_other_restaurants_are_still_listed_as_open(open_user, restaurant_id):
    async with open_user(city=RESTAURANTS[restaurant_id]["city"]) as user:
        found = await user.call("search_restaurants", limit=20)
    shown = {row["restaurant_id"] for row in found["restaurants"]}
    open_in_city = {
        row["id"]
        for row in RESTAURANTS.values()
        if row["is_open"] and row["city"] == RESTAURANTS[restaurant_id]["city"]
    }
    assert shown == open_in_city


async def test_closed_restaurants_take_no_orders(open_user):
    async with open_user() as user:
        error = await user.error("add_to_cart", dish_id=CLOSED_RESTAURANT_DISH)
        assert error["code"] == "RESTAURANT_CLOSED"


async def test_an_order_is_tracked_and_cannot_be_cancelled_late(open_user, db):
    async with open_user() as user:
        order = (await order_dish(user, VEG_DISH))["order"]
        assert (await user.call("track_order", order_id=order["order_id"]))["status"] == "PLACED"
        earlier = utc_now() - timedelta(seconds=100)
        db.execute(update(Order).where(Order.id == order["order_id"]).values(placed_at=earlier))
        db.commit()
        assert (await user.call("track_order"))["status"] == "PREPARING"
        error = await user.error("cancel_order", order_id=order["order_id"])
        assert error["code"] == "CANNOT_CANCEL"


@pytest.mark.parametrize("sent", ["null", "None", "[]"])
async def test_the_text_null_is_not_an_allergen(open_user, sent):
    async with open_user() as user:
        found = await user.call("search_restaurants", exclude_allergens=sent)
        assert found["applied_limits"]["allergens"] == []


@pytest.mark.parametrize("sent", ['["peanut"]', "peanut", "peanuts, soy", ["Peanut"]])
async def test_allergens_sent_as_text_still_count(open_user, sent):
    async with open_user() as user:
        found = await user.call("search_restaurants", exclude_allergens=sent)
        expected = ["peanut", "soy"] if "soy" in sent else ["peanut"]
        assert found["applied_limits"]["allergens"] == expected


async def test_a_misspelled_allergy_is_taken_back_whole(open_user):
    async with open_user(city="Bengaluru") as user:
        await user.call("save_limits", exclude_allergens=["pinuts"])
        cart = await user.call("remove_allergy", allergens=["peanut"])
        assert cart["applied_allergens"] == []
