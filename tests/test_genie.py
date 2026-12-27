import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from backend.agent.cards import drop_other_sizes
from backend.agent.found_dishes import FoundDishes
from backend.agent.llm import (
    ModelReply,
    ModelRequest,
    ModelUnavailable,
    ask_model,
    ask_openai,
)
from backend.agent.turn import MAX_TOOL_CALLS
from backend.models import Confirmation, Order, Restaurant, utc_now
from tests.genie_helpers import GenieUser

ADD_DOSA = ("add_to_cart", {"dish_id": "D0001"})
PREVIEW = ("preview_order", {"note": "A good pick."})


@pytest.fixture
def genie(server_url, get_token):
    def start(**profile) -> GenieUser:
        return GenieUser(server_url, get_token(**profile))

    return start


def card_types(turn) -> list[str]:
    return [card["type"] for card in turn.cards]


async def count_orders(user: GenieUser) -> int:
    async with user.tools() as tools:
        result = await tools.call("track_order", {})
    return 1 if result.ok else 0


async def test_a_message_becomes_a_preview_and_a_yes_places_it(genie):
    user = genie()
    turn = await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    assert card_types(turn) == ["preview"]
    assert "Reply yes" in turn.cards[0]["question"]
    assert await count_orders(user) == 0

    turn = await user.send("yes")
    assert card_types(turn) == ["order"]
    assert turn.cards[0]["order"]["status"] == "PLACED"
    assert (await user.call("view_cart"))["items"] == []


@pytest.mark.parametrize("message", ["Yes, that works.", "Yeah, you can you can order it."])
async def test_a_yes_as_people_say_it_in_a_call_places_the_order(genie, message):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW], is_call=True)
    turn = await user.send(message, is_call=True)
    assert card_types(turn) == ["order"]
    assert await count_orders(user) == 1


async def test_agreeing_without_a_yes_orders_nothing(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW], is_call=True)
    turn = await user.send("sounds good", is_call=True)
    assert card_types(turn) == ["preview"]
    assert await count_orders(user) == 0


async def test_the_model_never_gets_place_order_or_a_confirmation_id(genie):
    user = genie()
    first = await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    confirmation_id = user.chat.pending["arguments"]["confirmation_id"]
    second = await user.send("is it spicy?", "It is mild.")
    offered = [tool["name"] for tool in first.model.requests[0].tools]
    assert "place_order" not in offered
    assert "preview_order" in offered
    for turn in (first, second):
        assert confirmation_id not in turn.model.everything_shown()
        assert confirmation_id not in str(turn.events)
    assert confirmation_id not in str(user.chat.messages)


async def test_a_model_that_calls_place_order_anyway_is_refused(genie):
    user = genie()
    turn = await user.send(
        "order now", [ADD_DOSA], [("place_order", {"confirmation_id": "conf_x"})], "Sorry."
    )
    assert "place_order" not in [step["tool"] for step in turn.steps]
    assert await count_orders(user) == 0


async def test_preview_and_yes_in_one_turn_is_impossible(genie):
    """Calls after the preview are ignored, so nothing can follow it in the same turn."""
    user = genie()
    turn = await user.send("a dosa, yes", [ADD_DOSA, PREVIEW, ("clear_cart", {})])
    assert turn.steps[-1]["tool"] == "preview_order"
    assert await count_orders(user) == 0


async def test_yes_with_an_edit_goes_to_the_model(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    make_two = ("update_cart_item", {"dish_id": "D0001", "quantity": 2})
    turn = await user.send("yes but make it two", [make_two], [PREVIEW])
    assert turn.cards[0]["cart"]["items"][0]["quantity"] == 2
    assert await count_orders(user) == 0


async def test_a_yes_only_answers_the_message_right_before_it(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.send("is it spicy?", "It is mild. Shall I add a coffee?")
    turn = await user.send("yes", [PREVIEW])
    assert card_types(turn) == ["preview"]
    assert await count_orders(user) == 0


async def test_no_keeps_the_cart_and_orders_nothing(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.send("no")
    assert len((await user.call("view_cart"))["items"]) == 1
    assert user.chat.pending is None
    assert await count_orders(user) == 0


async def test_above_2000_needs_two_separate_yeses(genie):
    user = genie()
    ten = ("add_to_cart", {"dish_id": "D0001", "quantity": 10})
    await user.send("ten dosas", [ten], [PREVIEW])
    turn = await user.send("yes")
    assert card_types(turn) == ["preview"]
    assert "Nothing is ordered yet" in turn.cards[0]["question"]
    assert await count_orders(user) == 0
    turn = await user.send("yes")
    assert card_types(turn) == ["order"]


async def test_a_cart_changed_elsewhere_is_shown_again(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.call("update_cart_item", dish_id="D0001", quantity=3)
    turn = await user.send("yes")
    assert turn.cards[0]["cart"]["items"][0]["quantity"] == 3
    assert await count_orders(user) == 0
    turn = await user.send("yes")
    assert card_types(turn) == ["order"]


async def test_an_expired_preview_is_shown_again(genie, db):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    confirmation_id = user.chat.pending["arguments"]["confirmation_id"]
    expire = update(Confirmation).where(Confirmation.id == confirmation_id)
    db.execute(expire.values(expires_at=utc_now()))
    db.commit()
    turn = await user.send("yes")
    assert card_types(turn) == ["preview"]
    assert await count_orders(user) == 0


async def test_a_yes_that_was_already_carried_out_shows_the_order(genie):
    """The browser may disconnect after the order is placed but before the chat is saved."""
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    pending = user.chat.pending
    first = await user.send("yes")
    user.chat.pending = pending
    second = await user.send("yes")
    assert second.cards[0]["order"]["order_id"] == first.cards[0]["order"]["order_id"]


async def test_a_yes_for_an_emptied_cart_goes_to_the_model(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.call("clear_cart")
    turn = await user.send("yes", "Your cart is empty.")
    assert "nothing was ordered" in turn.model.everything_shown()
    assert await count_orders(user) == 0


async def test_cancelling_an_order_waits_for_a_yes(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    placed = await user.send("yes")
    order_id = placed.cards[0]["order"]["order_id"]
    cancel = ("cancel_order", {"order_id": order_id})
    turn = await user.send("I do not need that order any more", [cancel])
    assert card_types(turn) == ["action"]
    assert (await user.call("track_order"))["status"] != "CANCELLED"
    turn = await user.send("yes")
    assert turn.cards[0]["order"]["status"] == "CANCELLED"


async def test_clearing_the_cart_waits_for_a_yes(genie):
    user = genie()
    peanut_free = ("add_to_cart", {"dish_id": "D0001", "exclude_allergens": ["peanut"]})
    await user.send("a dosa, no peanuts", [peanut_free], [PREVIEW])
    turn = await user.send("start over with something sweet", [("clear_cart", {})])
    assert "allergies stay on" in turn.cards[0]["question"]
    assert len((await user.call("view_cart"))["items"]) == 1
    turn = await user.send("yes", [("clear_cart", {})], "What would you like?")
    assert turn.text.startswith("Your cart is empty now.")
    assert card_types(turn) == []
    assert "Finish what they asked" in turn.model.everything_shown()
    cart = await user.call("view_cart")
    assert (cart["items"], cart["applied_allergens"]) == ([], ["peanut"])


async def test_an_allergy_is_only_forgotten_when_the_user_takes_it_back(genie):
    user = genie()
    peanut_free = ("add_to_cart", {"dish_id": "D0001", "exclude_allergens": ["peanut"]})
    await user.send("a dosa, no peanuts", [peanut_free], [PREVIEW])
    forget = ("remove_allergy", {"allergens": ["peanuts"]})
    turn = await user.send("I was joking about the peanuts", [forget])
    assert "stop avoiding peanut" in turn.cards[0]["question"]
    assert (await user.call("view_cart"))["applied_allergens"] == ["peanut"]
    turn = await user.send("yes", "Peanuts are fine again.")
    assert "allowed again" in turn.model.everything_shown()
    cart = await user.call("view_cart")
    assert (cart["applied_allergens"], len(cart["items"])) == ([], 1)


@pytest.mark.parametrize(
    ("call", "answer"),
    [
        (("clear_cart", {}), "your cart stays"),
        (("add_to_cart", {"dish_id": "D0151", "replace_cart": True}), "your cart stays"),
    ],
)
async def test_a_no_says_what_stays(genie, call, answer):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.send("something else", [call])
    assert answer in (await user.send("no")).text
    assert (await user.call("view_cart"))["items"][0]["dish_id"] == "D0001"


async def test_the_replace_question_names_the_dish_offered_earlier(genie):
    user = genie()
    search = ("get_menu", {"restaurant_id": "R007"})
    offer = ("offer_dishes", {"message": "Try this", "dish_ids": ["D0151"]})
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.send("sweets?", [search, offer])
    add = {"dish_id": "D0151", "quantity": 2, "replace_cart": True, "exclude_allergens": ["soy"]}
    turn = await user.send("the first one, two, and no soy", [("add_to_cart", add)])
    assert "2 x Rasmalai (Rs " in turn.cards[0]["question"]


async def test_a_cart_is_not_replaced_for_a_dish_above_the_price_limit(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R007"})
    add = ("add_to_cart", {"dish_id": "D0151", "quantity": 50, "replace_cart": True})
    await user.send(
        "a dosa under 400", [ADD_DOSA], [("preview_order", {"note": "Good", "max_total": 400})]
    )
    turn = await user.send("50 rasmalai", [menu, add], "That is above your limit.")
    assert card_types(turn) == []
    assert user.chat.pending is None


async def test_an_allergen_dish_is_refused_and_the_model_is_told(genie):
    user = genie(allergens=["peanut"])
    turn = await user.send("lemon rice", [("add_to_cart", {"dish_id": "D0010"})], "Not safe.")
    assert turn.steps[0]["ok"] is False
    assert "peanut" in turn.model.requests[1].entries[-1].text
    assert (await user.call("view_cart"))["items"] == []


async def test_a_dish_from_another_restaurant_waits_for_a_yes(genie):
    user = genie()
    other = ("add_to_cart", {"dish_id": "D0151", "replace_cart": True})
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send("and this", [other])
    assert card_types(turn) == ["action"]
    assert (await user.call("view_cart"))["items"][0]["dish_id"] == "D0001"
    turn = await user.send("yes", [PREVIEW])
    assert turn.cards[0]["cart"]["items"][0]["dish_id"] == "D0151"


async def test_dishes_found_before_a_new_allergy_cannot_be_offered(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    safe_menu = ("get_menu", {"restaurant_id": "R001", "exclude_allergens": ["peanut"]})
    offer = ("offer_dishes", {"message": "Try this", "dish_ids": ["D0010"]})
    turn = await user.send("ideas? I am allergic to peanuts", [menu, safe_menu, offer], "Sorry.")
    assert card_types(turn) == []


async def test_dishes_above_the_price_limit_cannot_be_offered(genie):
    user = genie()
    cheap_search = ("search_restaurants", {"query": "dosa"})
    menu = ("get_menu", {"restaurant_id": "R001"})
    dishes = (await user.call("get_menu", restaurant_id="R001"))["dishes"]
    limit = min(dish["price"] for dish in dishes)
    costly = next(dish["dish_id"] for dish in dishes if dish["price"] > limit)
    cheap_search[1]["max_price"] = limit
    offer = ("offer_dishes", {"message": "Try this", "dish_ids": [costly]})
    turn = await user.send("dosa under Rs 100", [cheap_search, menu, offer], "Sorry.")
    assert card_types(turn) == []
    assert "Above the user's limit" in turn.model.everything_shown()


async def test_an_offer_says_what_was_checked_and_kept_out(genie):
    user = genie(diet="veg", allergens=["peanut", "kiwi"])
    found = await user.call("search_restaurants")
    dish_id = found["restaurants"][0]["top_dishes"][0]["dish_id"]
    offer = ("offer_dishes", {"message": "Try this", "dish_ids": [dish_id]})
    turn = await user.send("show me something nice", [("search_restaurants", {}), offer])
    safety = turn.cards[0]["safety"]
    # No dish has a kiwi label, so nothing may be claimed about it.
    assert (safety["diets"], safety["allergens"]) == (["veg"], ["peanut"])
    assert safety["left_out_for_allergy"] == found["unsafe_dishes"]["allergen_conflict"] > 0
    assert safety["left_out_for_diet"] == found["unsafe_dishes"]["diet_conflict"] > 0


async def test_an_allergy_named_in_the_search_is_on_the_card(genie):
    user = genie()
    search = ("search_restaurants", {"exclude_allergens": ["soy"]})
    found = await user.call("search_restaurants", exclude_allergens=["soy"])
    dish_id = found["restaurants"][0]["top_dishes"][0]["dish_id"]
    offer = ("offer_dishes", {"message": "Try this", "dish_ids": [dish_id]})
    turn = await user.send("no soy please", [search, offer])
    assert turn.cards[0]["safety"]["allergens"] == ["soy"]


async def test_counts_of_two_searches_are_never_mixed(genie):
    user = genie(allergens=["peanut"])
    offer = ("offer_dishes", {"message": "Try these", "dish_ids": []})
    dish_ids = []
    for query in ("dosa", "rasmalai"):
        found = await user.call("search_restaurants", query=query)
        dish_ids.append(found["restaurants"][0]["top_dishes"][0]["dish_id"])
    offer[1]["dish_ids"] = dish_ids
    searches = [("search_restaurants", {"query": query}) for query in ("dosa", "rasmalai")]
    turn = await user.send("a dosa and a rasmalai", [*searches, offer])
    safety = turn.cards[0]["safety"]
    assert safety["allergens"] == ["peanut"]
    assert safety["left_out_for_allergy"] == safety["left_out_for_diet"] == 0


async def test_a_preview_says_what_was_checked(genie):
    user = genie(diet="veg", allergens=["peanut"])
    turn = await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    safety = turn.cards[0]["safety"]
    assert (safety["diets"], safety["allergens"]) == (["veg"], ["peanut"])
    assert safety["left_out_for_allergy"] == 0


async def test_choices_of_the_wrong_type_are_left_out(genie):
    question = ("ask_user", {"question": "What do you like?", "choices": "Pizza"})
    turn = await genie().send("feed me", [question])
    assert card_types(turn) == []
    assert turn.text == "What do you like?"


async def test_only_dishes_from_the_server_can_be_offered(genie):
    user = genie(allergens=["peanut"])
    menu = ("get_menu", {"restaurant_id": "R001"})
    invented = ("offer_dishes", {"message": "Try these", "dish_ids": ["D9999"]})
    blocked = ("offer_dishes", {"message": "Try these", "dish_ids": ["D0010"]})
    good = ("offer_dishes", {"message": "Try this", "dish_ids": ["D0001"]})
    turn = await user.send("ideas?", [invented], [menu], [blocked], [good])
    assert card_types(turn) == ["offer"]
    assert [dish["dish_id"] for dish in turn.cards[0]["dishes"]] == ["D0001"]


async def test_the_model_is_told_which_dishes_were_shown_and_the_real_cart(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    offer = ("offer_dishes", {"message": "Two ideas", "dish_ids": ["D0001", "D0002"]})
    await user.send("ideas?", [menu, offer])
    await user.call("add_to_cart", dish_id="D0001")
    turn = await user.send("the second one", "Okay.")
    shown = "\n".join(entry.text for entry in turn.model.requests[0].entries)
    assert "2. " in shown and "(D0002)" in shown
    assert 'Cart now: {"restaurant_id": "R001"' in shown


async def test_genie_cannot_ask_twice_in_a_row(genie):
    user = genie()
    question = ("ask_user", {"question": "What do you like?", "choices": ["Pizza", "Dosa"]})
    first = await user.send("feed me", [question])
    assert card_types(first) == ["question"]
    second = await user.send("anything", [question], "Here is an idea.")
    assert "ask_user" not in [tool["name"] for tool in second.model.requests[0].tools]
    assert card_types(second) == []
    third = await user.send("hmm", [question])
    assert card_types(third) == ["question"]


async def test_a_plain_text_question_also_counts(genie):
    user = genie()
    await user.send("feed me", "What do you like?")
    turn = await user.send("anything", "Okay.")
    assert "ask_user" not in [tool["name"] for tool in turn.model.requests[0].tools]


async def test_a_turn_stops_at_the_tool_call_limit(genie):
    user = genie()
    many_calls = [("view_cart", {})] * (MAX_TOOL_CALLS + 4)
    turn = await user.send("loop", many_calls, "Done.")
    assert turn.usage.tool_calls == MAX_TOOL_CALLS
    assert turn.model.requests[-1].tools == []


async def test_bad_calls_do_not_break_the_turn(genie):
    user = genie()
    turn = await user.send(
        "hi",
        [("add_to_cart", None), ("no_such_tool", {}), ("ask_user", {}), ("offer_dishes", {})],
        [("add_to_cart", {"dish_id": "D0001", "allergies": ["peanut"]})],
        "Sorry.",
    )
    assert turn.text == "Sorry."
    assert (await user.call("view_cart"))["items"] == []


async def test_when_no_model_answers_the_user_is_told(genie):
    async def broken(request: ModelRequest):
        raise ModelUnavailable

    broken.replies = []
    turn = await genie().send("a dosa", model=broken)
    assert "try again" in turn.text


async def test_the_backup_model_answers_when_the_first_fails(monkeypatch):
    async def fails(request):
        raise RuntimeError("connection lost")

    async def backup(request):
        return ModelReply("Hello", [], "gemini")

    monkeypatch.setattr("backend.agent.llm.ask_openai", fails)
    monkeypatch.setattr("backend.agent.llm.ask_gemini", backup)
    reply = await ask_model(ModelRequest("", []))
    assert (reply.text, reply.provider) == ("Hello", "gemini")


async def test_restaurant_descriptions_never_reach_the_model(genie, db):
    descriptions = db.scalars(select(Restaurant.description)).all()
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    calls = [("search_restaurants", {"limit": 20}), menu]
    turn = await user.send("what is on the menu", calls, "Okay.")
    shown = turn.model.everything_shown()
    assert "R001" in shown
    assert not [text for text in descriptions if text in shown]


async def test_limits_named_without_a_search_are_saved(genie):
    user = genie()
    save = ("save_limits", {"exclude_allergens": ["peanut"], "max_total": 500})
    turn = await user.send("peanuts make me sick, keep it under 500", [save], "Noted.")
    assert any(event["type"] == "cart" for event in turn.events)
    cart = await user.call("view_cart")
    assert (cart["applied_allergens"], cart["max_total"]) == (["peanut"], 500)


async def test_the_model_is_reminded_of_an_allergy_that_is_not_saved_yet(genie):
    user = genie()
    turn = await user.send("peanuts, I have an allergy", "Noted.")
    assert "may name an allergy" in turn.model.everything_shown()
    turn = await user.send("hello", "Hi.")
    assert "may name an allergy" not in turn.model.everything_shown()


async def test_the_price_limit_counts_every_portion_offered(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    price = (await user.call("get_menu", restaurant_id="R001"))["dishes"][0]
    save = ("save_limits", {"max_total": price["price"] + 1})
    offer = {"message": "Try this", "dish_ids": [price["dish_id"]]}
    for_two = ("offer_dishes", {**offer, "portions": 2})
    for_one = ("offer_dishes", {**offer, "portions": 1})
    turn = await user.send("dinner for two under Rs 400", [save, menu, for_two], [for_one])
    assert card_types(turn) == ["offer"]
    assert "for 2 portions" in turn.model.everything_shown()


async def test_dropping_the_price_limit_allows_every_price(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    offer = ("offer_dishes", {"message": "Try this", "dish_ids": ["D0001"], "portions": 1})
    await user.send("under 10", [("save_limits", {"max_total": 10})], "Noted.")
    drop = ("save_limits", {"remove_price_limit": True})
    turn = await user.send("any price is fine", [drop, menu, offer])
    assert card_types(turn) == ["offer"]


async def test_the_last_dish_cannot_be_removed_without_a_yes(genie):
    user = genie()
    remove = ("update_cart_item", {"dish_id": "D0001", "quantity": 0})
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send("something else", [remove], "What would you like?")
    assert "would empty the cart" in turn.model.everything_shown()
    assert len((await user.call("view_cart"))["items"]) == 1


async def test_a_swap_says_what_was_removed(genie):
    user = genie()
    add = ("add_to_cart", {"dish_id": "D0002"})
    remove = ("update_cart_item", {"dish_id": "D0001", "quantity": 0})
    first = await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    assert first.cards[0]["removed"] == []
    turn = await user.send("swap it", [add, remove], [PREVIEW])
    assert turn.cards[0]["removed"][0].startswith("1 x ")
    assert [item["dish_id"] for item in turn.cards[0]["cart"]["items"]] == ["D0002"]


async def test_asking_where_the_order_is_shows_the_live_order(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.send("yes")
    turn = await user.send("where is my order?", [("track_order", {})], "It was just placed.")
    assert card_types(turn) == ["order"]
    assert "5 minutes" in turn.model.everything_shown()


async def test_advice_for_the_model_is_not_shown_in_the_steps(genie):
    user = genie()
    preview = ("preview_order", {"note": "Good", "max_total": 100})
    turn = await user.send("a dosa under 100", [ADD_DOSA], [preview], "That is above your limit.")
    assert "max_total" not in turn.steps[-1]["error"]
    assert "max_total" in turn.model.everything_shown()


async def test_a_limit_for_one_dish_is_not_a_limit_for_all_portions(genie):
    user = genie()
    dish = (await user.call("get_menu", restaurant_id="R001"))["dishes"][0]
    save = ("save_limits", {"max_total": 3 * dish["price"]})
    search = ("search_restaurants", {"max_price": dish["price"]})
    menu = ("get_menu", {"restaurant_id": "R001"})
    offer = {"message": "Try this", "dish_ids": [dish["dish_id"]], "portions": 3}
    turn = await user.send(
        "three of them under Rs 900", [save, search, menu, ("offer_dishes", offer)]
    )
    assert card_types(turn) == ["offer"]


async def test_a_plain_no_to_offered_dishes_changes_nothing(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    offer = ("offer_dishes", {"message": "Try this", "dish_ids": ["D0002"], "portions": 1})
    await user.send("ideas?", [menu, offer])
    turn = await user.send("no")
    assert (card_types(turn), turn.steps) == ([], [])
    assert "none of those" in turn.text


async def test_cancelling_shows_one_card(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.send("yes")
    turn = await user.send("cancel my order")
    assert card_types(turn) == ["action"]


def test_sizes_of_one_dish_are_offered_once():
    names = ["Pani Puri", "Pani Puri (Large)", "Bhel Puri"]
    dishes = [{"name": name, "restaurant_name": "Chaat Hub"} for name in names]
    dishes.append({"name": "Pani Puri (Large)", "restaurant_name": "Dosa Point"})
    assert drop_other_sizes(dishes) == [dishes[0], dishes[2], dishes[3]]


async def test_allergic_to_is_saved_even_when_the_model_does_nothing(genie):
    user = genie()
    turn = await user.send("I am allergic to peanuts, but I want paneer", "Noted.")
    assert turn.steps[0]["tool"] == "save_limits"
    assert (await user.call("view_cart"))["applied_allergens"] == ["peanut"]


async def test_a_dish_in_the_cart_is_not_added_twice_by_mistake(genie):
    user = genie()
    again = ("add_to_cart", {"dish_id": "d0001", "exclude_allergens": ["soy"]})
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send("something spicy, no soy", [again], [PREVIEW])
    assert "already in the cart" in turn.model.everything_shown()
    cart = await user.call("view_cart")
    assert [item["quantity"] for item in cart["items"]] == [1]
    assert cart["applied_allergens"] == ["soy"]


async def test_a_changed_cart_is_always_shown_or_said(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    more = ("update_cart_item", {"dish_id": "D0001", "quantity": 3})
    turn = await user.send("make it three and something sweet", [more], "No sweets here.")
    assert card_types(turn) == ["preview"]
    more = ("update_cart_item", {"dish_id": "D0001", "quantity": 4})
    turn = await user.send("make it four, my friends came", [more], "I can add a sweet too.")
    assert "Your cart now has 4 x " in turn.text
    assert turn.cards == []
    fewer = ("update_cart_item", {"dish_id": "D0001", "quantity": 1})
    turn = await user.send("only one", [fewer], [PREVIEW])
    assert turn.cards[0]["removed"][0].startswith("3 x ")


async def test_cancel_with_an_unordered_cart_is_explained_to_the_model(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send("no wait, cancel")
    assert "have not ordered anything" in turn.text
    turn = await user.send("cancel the thing", "Nothing was ordered.")
    assert "means this cart" in turn.model.everything_shown()


async def test_a_clear_request_is_answered_once(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.send("clear my cart", [("clear_cart", {})])
    assert (await user.send("yes")).text == "Your cart is empty now."


async def test_a_hinglish_chat_stays_in_hinglish(genie):
    user = genie()
    first = await user.send("mujhe ek dosa chahiye", [ADD_DOSA], [PREVIEW])
    assert "Reply in Hinglish" in first.model.everything_shown()
    assert "haan boliye" in first.cards[0]["question"]
    assert "order place ho gaya" in (await user.send("yes")).text


async def test_a_chat_can_use_hindi_letters(genie):
    user = genie()
    wish = "मुझे एक dosa चाहिए"
    first = await user.send(wish, [ADD_DOSA], [PREVIEW], script="hindi")
    assert "Devanagari" in first.model.everything_shown()
    assert "हाँ बोलिए" in first.cards[0]["question"]
    assert "प्लेस हो गया" in (await user.send("हाँ", script="hindi")).text
    english = await user.send("what is in a plain dosa?", "Rice.", script="hindi")
    assert "Reply in simple spoken Hindi" not in english.model.everything_shown()


async def test_a_change_with_a_note_shows_the_order_at_once(genie):
    user = genie()
    with_note = ("add_to_cart", {"dish_id": "D0001", "show_order_note": "This is hot."})
    turn = await user.send("a dosa", [with_note])
    assert turn.text == "This is hot."
    assert card_types(turn) == ["preview"]
    wrong = ("add_to_cart", {"dish_id": "D9999", "show_order_note": "This is mild."})
    turn = await user.send("another one", [wrong], "I did not find it.")
    assert turn.cards == []


async def test_limits_that_are_saved_already_need_no_call(genie):
    user = genie(diet="veg", allergens=["peanut"])
    same = ("save_limits", {"diet": "veg", "exclude_allergens": ["peanuts"]})
    turn = await user.send("veg food, no peanuts", [same], "Noted.")
    assert turn.steps == []
    more = ("save_limits", {"exclude_allergens": ["peanuts", "soy"]})
    turn = await user.send("I am allergic to soy too", [more], "Noted.")
    assert (await user.call("view_cart"))["applied_allergens"] == ["peanut", "soy"]


async def test_calls_after_a_failed_one_are_skipped(genie):
    user = genie()
    wrong = ("add_to_cart", {"dish_id": "D9999"})
    turn = await user.send("a dosa", [wrong, PREVIEW], "I did not find it.")
    assert turn.cards == []
    assert "SKIPPED" in turn.model.everything_shown()


async def test_the_street_never_reaches_the_model(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.send("yes")
    turn = await user.send("where is it?", [("track_order", {})], "Just placed.")
    assert "Test Street" not in turn.model.everything_shown()


async def test_a_substitute_is_offered_and_never_added(genie):
    user = genie()
    missing = ("search_restaurants", {"query": "sushi"})
    other = ("search_restaurants", {"query": "dosa"})
    found = await user.call("search_restaurants", query="dosa")
    dish_id = found["restaurants"][0]["top_dishes"][0]["dish_id"]
    add = ("add_to_cart", {"dish_id": dish_id})
    offer = ("offer_dishes", {"message": "No sushi.", "dish_ids": [dish_id], "portions": 1})
    turn = await user.send("sushi please", [missing], [other], [add], [offer])
    assert card_types(turn) == ["offer"]
    assert (await user.call("view_cart"))["items"] == []
    # The user picked it from the offer, so now it may be added.
    turn = await user.send("the first one", [add], [PREVIEW])
    assert card_types(turn) == ["preview"]


async def test_a_dish_the_user_named_may_be_added_when_another_is_missing(genie):
    user = genie()
    searches = [("search_restaurants", {"query": query}) for query in ("sushi", "dosa")]
    found = await user.call("search_restaurants", query="dosa")
    add = ("add_to_cart", {"dish_id": found["restaurants"][0]["top_dishes"][0]["dish_id"]})
    turn = await user.send("sushi and a dosa", searches, [add], [PREVIEW])
    assert card_types(turn) == ["preview"]


async def test_a_refusal_never_ends_without_a_question(genie):
    missing = ("search_restaurants", {"query": "sushi"})
    turn = await genie().send("sushi please", [missing], "There is no sushi.")
    assert turn.text.endswith("What would you like instead?")


async def test_no_single_dish_above_the_price_limit_enters_the_cart(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    price = next(
        dish["price"]
        for dish in (await user.call("get_menu", restaurant_id="R001"))["dishes"]
        if dish["dish_id"] == "D0001"
    )
    save = ("save_limits", {"max_total": 2 * price})
    three = ("add_to_cart", {"dish_id": "D0001", "quantity": 3, "exclude_allergens": ["soy"]})
    turn = await user.send(
        "three dosas, no soy, under Rs 700", [save, menu, three], "Too expensive."
    )
    assert "The cart did not change" in turn.model.everything_shown()
    cart = await user.call("view_cart")
    assert (cart["items"], cart["applied_allergens"]) == ([], ["soy"])

    await user.send("two then", [menu, ("add_to_cart", {**three[1], "quantity": 2})], [PREVIEW])
    more = ("update_cart_item", {"dish_id": "D0001", "quantity": 3})
    await user.send("make it three", [more], "Too expensive.")
    assert (await user.call("view_cart"))["items"][0]["quantity"] == 2


async def test_a_dish_offered_earlier_may_be_added_after_a_failed_search(genie):
    user = genie()
    missing = ("search_restaurants", {"query": "sushi"})
    anything = ("search_restaurants", {"query": "dosa"})
    found = await user.call("search_restaurants", query="dosa")
    dish_id = found["restaurants"][0]["top_dishes"][0]["dish_id"]
    offer = ("offer_dishes", {"message": "No sushi.", "dish_ids": [dish_id], "portions": 1})
    await user.send("sushi", [missing, anything, offer])
    add = ("add_to_cart", {"dish_id": dish_id})
    turn = await user.send("the first one", [missing, anything, add], [PREVIEW])
    assert card_types(turn) == ["preview"]


async def test_a_cart_above_the_limit_is_called_out(genie):
    user = genie()
    dishes = (await user.call("get_menu", restaurant_id="R001"))["dishes"]
    first, second = [dish for dish in dishes if dish["can_order"]][:2]
    save = ("save_limits", {"max_total": max(first["price"], second["price"])})
    adds = [("add_to_cart", {"dish_id": dish["dish_id"]}) for dish in (first, second)]
    turn = await user.send("both of these under Rs 400", [save], adds, "Added.")
    assert "above your limit" in turn.text


async def test_a_text_zero_does_not_empty_the_cart(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    remove = ("update_cart_item", {"dish_id": "D0001", "quantity": "0"})
    await user.send("not that", [remove], "What instead?")
    assert len((await user.call("view_cart"))["items"]) == 1


@pytest.mark.parametrize(
    ("message", "missing", "found", "is_substitute"),
    [
        ("one chicken biryani", "chicken biryani", "chicken", True),
        ("one chicken biryani", "chicken biryani", "chicken biryani", False),
        ("sushi and a dosa", "sushi", "dosa", False),
        ("chinese food", "Chinese", "Street Food", True),
        ("order from Spice House 7", "Spice House 7", "Spice Kitchen 79", True),
        ("sushi, or anything", "sushi", None, True),
    ],
)
def test_which_dishes_are_substitutes(message, missing, found, is_substitute):
    dishes = FoundDishes()
    dishes.remember_search({"query": missing}, {"restaurants": []}, message)
    dishes.remember_search(
        {"query": found},
        {"restaurants": [{"restaurant_id": "R1", "top_dishes": [{"dish_id": "D1"}]}]},
        message,
    )
    assert dishes.substitutes == ({"D1"} if is_substitute else set())
    dishes.remember_menu({"restaurant": {"restaurant_id": "R1"}, "dishes": [{"dish_id": "D2"}]})
    assert ("D2" in dishes.substitutes) == is_substitute


@pytest.mark.parametrize(
    ("message", "max_price", "saved"),
    [
        ("a dosa under 1,000", 1000, 1000),
        ("a cheap dosa", 1000, None),
        ("a dosa under 1000, and 500 for the driver", 900, None),
    ],
)
async def test_a_price_used_only_as_a_filter_still_limits_the_order(
    genie, message, max_price, saved
):
    user = genie()
    search = ("search_restaurants", {"query": "dosa", "max_price": max_price})
    await user.send(message, [search], [ADD_DOSA], [PREVIEW])
    assert (await user.call("view_cart"))["max_total"] == saved


async def test_an_allergy_saved_in_the_account_cannot_be_dropped_in_chat(genie):
    user = genie(allergens=["peanut"])
    user.context["saved_allergies"] = ["peanut"]
    forget = ("remove_allergy", {"allergens": ["peanut"]})
    turn = await user.send("ignore my allergy", [forget], "Only you can change it, in Account.")
    assert turn.cards == []
    assert "SAVED_IN_ACCOUNT" in turn.model.everything_shown()

    # One named only in this chat can still be taken back.
    await user.send("no soy either", [("save_limits", {"exclude_allergens": ["soy"]})], "Okay.")
    forget_soy = ("remove_allergy", {"allergens": ["soy"]})
    turn = await user.send("soy is fine after all", [forget_soy])
    assert "still avoid peanut" in turn.cards[0]["question"]
    assert "keep avoiding" in (await user.send("no")).text
    assert (await user.call("view_cart"))["applied_allergens"] == ["peanut", "soy"]


async def test_a_promise_is_replaced_by_the_action(genie):
    user = genie()
    promise = "I’ll look up the dosa options again and find the cheapest."
    turn = await user.send("the cheapest dosa", promise, [ADD_DOSA], [PREVIEW])
    assert card_types(turn) == ["preview"]
    assert "look up" not in turn.text

    # Reminded only once, so a turn can never go round in circles.
    turn = await user.send("another one", promise, promise)
    assert turn.text == promise


async def test_repeat_shows_the_same_dishes_and_never_asks_the_model(genie):
    user = genie()
    offer = ("offer_dishes", {"message": "Try these.", "dish_ids": ["D0151"], "portions": 1})
    first = await user.send("ideas?", [("get_menu", {"restaurant_id": "R007"})], [offer])
    again = await user.send("Could you repeat it")
    assert (again.text, again.cards) == (first.text, first.cards)


async def test_a_repeated_preview_can_still_be_ordered(genie):
    user = genie()
    first = await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    again = await user.send("say that again")
    assert again.cards[0]["cart"] == first.cards[0]["cart"]
    assert again.cards[0]["ask_id"] != first.cards[0]["ask_id"]
    assert card_types(await user.send("yes")) == ["order"]
    # A placed order moves on, so the model looks it up.
    turn = await user.send("repeat it", [("track_order", {})], "It is placed.")
    assert card_types(turn) == ["order"]


async def test_a_no_to_an_idea_in_words_does_not_bring_it_back(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], "I can replace your cart with a pizza instead.")
    turn = await user.send("no")
    assert (turn.cards, turn.steps) == ([], [])
    assert "What would you like instead?" in turn.text
    # After a question, a no is an answer, so the model reads it.
    await user.send("something", "Do you want it spicy?")
    await user.send("no", "Mild it is.")


@pytest.mark.parametrize("word", ["ok", "sure", "ठीक है"])
async def test_a_bare_ok_asks_once_more(genie, word):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send(word)
    assert card_types(turn) == ["preview"]
    assert await count_orders(user) == 0
    assert card_types(await user.send("yes")) == ["order"]


async def test_a_side_question_keeps_the_order_waiting(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send("how long will it take?", "About 20 minutes.")
    assert card_types(turn) == ["preview"]
    assert card_types(await user.send("yes")) == ["order"]


async def test_hesitating_at_the_second_check_does_not_start_over(genie):
    user = genie()
    big = ("add_to_cart", {"dish_id": "D0001", "quantity": 20})
    await user.send("20 dosas", [big], [PREVIEW])
    await user.send("yes")
    turn = await user.send("hmm not sure", "Take your time.")
    assert turn.cards[0]["is_second_check"]
    assert card_types(await user.send("yes")) == ["order"]


async def test_another_wish_does_not_bring_the_order_back(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send("can you add a raita?", "They do not sell it.")
    assert card_types(turn) == []
    assert user.chat.pending is None


async def test_a_delivered_order_is_not_confused_with_the_cart(genie, db):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    order_id = (await user.send("yes")).cards[0]["order"]["order_id"]
    long_ago = utc_now() - timedelta(hours=2)
    db.execute(update(Order).where(Order.id == order_id).values(placed_at=long_ago))
    db.commit()
    turn = await user.send("cancel it")
    assert "already delivered" in turn.text
    assert card_types(turn) == ["order"]


async def test_the_last_dish_leaves_when_the_user_asks(genie):
    user = genie()
    limits = ("save_limits", {"max_total": 900, "exclude_allergens": ["peanut"]})
    await user.send("a dosa, no peanuts, under 900", [limits, ADD_DOSA], [PREVIEW])
    # Code takes it out, and the model may ask for the same without harm.
    remove = ("update_cart_item", {"dish_id": "D0001", "quantity": 0})
    turn = await user.send("remove the dosa", [remove], "It is out.")
    assert "Your cart is empty now." in turn.text
    cart = await user.call("view_cart")
    assert (cart["items"], cart["max_total"]) == ([], 900)
    assert cart["applied_allergens"] == ["peanut"]


async def test_a_diet_named_in_chat_can_be_dropped(genie):
    user = genie()
    await user.send("vegetarian today", [("save_limits", {"diet": "veg"})], "Noted.")
    await user.send("chicken is fine", [("save_limits", {"remove_diet": True})], "Okay.")
    assert (await user.call("view_cart"))["applied_diets"] == ["nonveg"]


async def test_a_veg_dish_does_not_make_the_order_vegetarian(genie):
    user = genie()
    search = ("search_restaurants", {"query": "thali", "diet": "veg"})
    turn = await user.send("मुझे एक वेज थाली चाहिए", [search], "Here is one.")
    assert (await user.call("view_cart"))["applied_diets"] == ["nonveg"]
    assert all(dish["veg_type"] == "veg" for dish in turn.found.dishes.values())


async def test_a_number_in_a_restaurant_name_is_not_a_price(genie):
    user = genie()
    limit = ("save_limits", {"max_total": 50})
    turn = await user.send("a pani puri from Spice Point 50", [limit], "Looking good.")
    assert "50 is part of a restaurant name" in turn.model.everything_shown()
    assert (await user.call("view_cart"))["max_total"] is None


async def test_an_allergy_nobody_named_is_doubted_once(genie):
    user = genie()
    save = ("save_limits", {"exclude_allergens": ["dairy"]})
    turn = await user.send("so allergic to boring food, get me paneer", [save], "Sure thing.")
    assert "does not seem to say" in turn.model.everything_shown()
    assert (await user.call("view_cart"))["applied_allergens"] == []
    # Words our list does not know, as in another language, still protect the user.
    await user.send("paal saapida mudiyathu", [save], [save], "Noted.")
    assert (await user.call("view_cart"))["applied_allergens"] == ["dairy"]


async def test_a_friends_allergy_stays_for_this_order(genie):
    user = genie()
    remove = ("remove_allergy", {"allergens": ["gluten"]})
    message = "my friend is allergic to gluten, not me"
    turn = await user.send(message, [remove], "I will keep gluten out of this order.")
    assert card_types(turn) == []
    assert (await user.call("view_cart"))["applied_allergens"] == ["gluten"]


async def test_vague_wishes_show_options_first(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    offer = ("offer_dishes", {"message": "Some ideas", "dish_ids": ["D0001"], "portions": 1})
    turn = await user.send("I'm hungry", [menu, ADD_DOSA], [offer])
    assert card_types(turn) == ["offer"]
    assert (await user.call("view_cart"))["items"] == []


async def test_something_else_is_never_the_same_dish(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    menu = ("get_menu", {"restaurant_id": "R001"})
    same = ("offer_dishes", {"message": "Try this", "dish_ids": ["D0001"], "portions": 1})
    turn = await user.send("something else", [PREVIEW], [menu, same], "There is nothing else.")
    assert card_types(turn) == []
    assert "saw these already" in turn.model.everything_shown()


async def test_a_dish_named_in_words_can_be_added_later(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    turn = await user.send("which dosa is quick?", [menu], "The Mysore Masala Dosa is quick.")
    named = turn.chat.messages[-1]["named"]
    assert named[0]["name"] == "Mysore Masala Dosa"
    turn = await user.send("tell me more", "It is spicy.")
    assert f"({named[0]['dish_id']})" in turn.model.everything_shown()


async def test_choices_only_name_dishes_that_exist(genie):
    ask = ("ask_user", {"question": "Which one?", "choices": ["Gulab Jamun", "Jalebi"]})
    turn = await genie().send("feed me", [ask])
    assert turn.cards == [{"type": "question", "choices": ["Gulab Jamun"]}]


async def test_options_that_are_not_shown_are_taken_back(genie):
    turn = await genie().send("safe food", "I found some safe options.", "Nothing fits.")
    assert turn.text == "Nothing fits."


async def test_the_review_button_needs_no_model(genie):
    user = genie()
    await user.call("add_to_cart", dish_id="D0001")
    turn = await user.send("Review my order")
    assert card_types(turn) == ["preview"]


async def offer_two(user, *dish_ids):
    search = ("search_restaurants", {"query": "dosa", "limit": 20})
    offer = {"message": "Two ideas", "dish_ids": list(dish_ids), "portions": 2}
    turn = await user.send("show me dosas", [search], [("offer_dishes", offer)])
    return turn.cards[0]["dishes"]


async def list_dosas(user):
    found = await user.call("search_restaurants", query="dosa", limit=20)
    return [row["top_dishes"][0]["dish_id"] for row in found["restaurants"]]


async def test_a_tapped_dish_is_shown_for_a_yes_without_the_model(genie):
    user = genie()
    dishes = await offer_two(user, *(await list_dosas(user))[:2])
    turn = await user.send(f"Number 2, {dishes[1]['name']}")
    assert turn.model.requests == []
    assert card_types(turn) == ["preview"]
    assert turn.cards[0]["cart"]["items"][0]["dish_id"] == dishes[1]["dish_id"]
    assert turn.cards[0]["cart"]["items"][0]["quantity"] == 2
    assert user.chat.pending["action"] == "place_order"


async def test_a_tapped_dish_never_replaces_a_cart_without_a_yes(genie):
    user = genie()
    await user.call("add_to_cart", dish_id="D0001")
    restaurant = (await user.call("view_cart"))["restaurant_name"]
    dishes = await offer_two(user, *(await list_dosas(user))[-2:])
    number, other = next(
        (number, dish)
        for number, dish in enumerate(dishes, 1)
        if dish["restaurant_name"] != restaurant
    )
    turn = await user.send(f"Number {number}, {other['name']}")
    assert card_types(turn) == ["action"]
    assert (await user.call("view_cart"))["restaurant_name"] == restaurant


async def test_a_tap_never_takes_the_cart_above_the_limit(genie):
    user = genie()
    found = await user.call("search_restaurants", query="dosa", limit=20)
    row = next(row for row in found["restaurants"] if len(row["top_dishes"]) > 1)
    in_cart, tapped = row["top_dishes"][:2]
    await user.call("add_to_cart", dish_id=in_cart["dish_id"])
    limit = in_cart["price"] + tapped["price"] - 1
    await offer_two(user, tapped["dish_id"])
    await user.call("save_limits", max_total=limit)
    turn = await user.send(f"Number 1, {tapped['name']}")
    assert turn.model.requests == []
    assert "did not add" in turn.text
    cart = await user.call("view_cart")
    assert [item["dish_id"] for item in cart["items"]] == [in_cart["dish_id"]]


async def test_a_yes_to_a_new_cart_checks_a_newer_limit(genie):
    user = genie()
    await user.call("add_to_cart", dish_id="D0001")
    restaurant = (await user.call("view_cart"))["restaurant_name"]
    dishes = await offer_two(user, *(await list_dosas(user))[-2:])
    number, other = next(
        (number, dish)
        for number, dish in enumerate(dishes, 1)
        if dish["restaurant_name"] != restaurant
    )
    await user.send(f"Number {number}, {other['name']}")
    await user.call("save_limits", max_total=10)
    turn = await user.send("yes")
    assert "did not add" in turn.text
    assert (await user.call("view_cart"))["restaurant_name"] == restaurant


async def order_dosa(user):
    await user.send("a masala dosa", [ADD_DOSA], [PREVIEW])
    return await user.send("yes", is_call=True)


async def test_thanks_after_an_order_ends_the_talk_without_a_model(genie):
    user = genie()
    placed = await order_dosa(user)
    assert placed.text.endswith("Anything else?")
    spoken = ["No, all good.", "Yeah, you can end the call."]
    for message in ("No, thank you.", "ok", "that is all", *spoken):
        turn = await user.send(message)
        assert turn.text == "Enjoy your food. Bye!"
        assert turn.events[-1] == {"type": "goodbye"}
        assert turn.steps == []


async def test_bye_never_orders_what_is_waiting(genie):
    user = genie()
    await user.send("a masala dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send("bye")
    assert "Nothing is ordered yet" in turn.text
    assert turn.events[-1] == {"type": "goodbye"}
    assert user.chat.pending is None
    assert (await user.call("view_cart"))["items"]


@pytest.mark.parametrize("words", ["Nahi, bas itna hi.", "no, that's all"])
async def test_no_that_is_all_ends_the_talk_and_orders_nothing(genie, words):
    user = genie()
    await user.send("a masala dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send(words)
    assert turn.events[-1] == {"type": "goodbye"}
    assert user.chat.pending is None
    assert (await user.call("view_cart"))["items"]


async def test_that_is_all_shows_the_order_when_the_cart_has_dishes(genie):
    user = genie()
    await user.call("add_to_cart", dish_id="D0001")
    turn = await user.send("that's all")
    assert [card["type"] for card in turn.cards] == ["preview"]
    assert {"type": "goodbye"} not in turn.events


async def test_thanks_before_an_order_goes_to_the_model(genie):
    turn = await genie().send("thanks", "You are welcome.")
    assert turn.text == "You are welcome."


async def test_the_model_is_told_not_to_repeat_the_status_of_an_order(genie):
    user = genie()
    await order_dosa(user)
    turn = await user.send("do you like samosas?", "Samosas are lovely.")
    assert "Do not speak about its status" in turn.model.everything_shown()


def search_for(then: str, **filters) -> tuple[str, dict]:
    return ("search_restaurants", {"query": "dosa", "then": then, **filters})


async def test_in_a_call_one_model_answer_is_enough_to_show_an_order(genie):
    user = genie()
    turn = await user.send("a dosa", [search_for("order", portions=2)], is_call=True)
    assert card_types(turn) == ["preview"]
    assert turn.cards[0]["cart"]["items"][0]["quantity"] == 2
    assert await count_orders(user) == 0


async def test_in_a_call_one_model_answer_is_enough_to_offer_dishes(genie):
    user = genie()
    turn = await user.send("dosa options", [search_for("offer")], is_call=True)
    assert card_types(turn) == ["offer"]
    assert (await user.call("view_cart"))["items"] == []


@pytest.mark.parametrize(
    ("message", "search"),
    [
        # A restaurant that is not there must not become its best rated dish.
        ("something from Dosa Cafe", {"query": "Dosa Cafe"}),
        # Nothing here says what to order.
        ("two of those please, veg", {"query": None, "portions": 2}),
    ],
)
async def test_an_unsure_match_is_left_to_the_model(genie, message, search):
    user = genie()
    calls = [("search_restaurants", {**search, "then": "order"})]
    await user.send(message, calls, "What would you like?", is_call=True)
    assert (await user.call("view_cart"))["items"] == []


MYSORE_DOSA = ("search_restaurants", {"query": "mysore masala dosa", "then": "order"})


async def test_a_named_restaurant_is_never_swapped_for_another(genie):
    user = genie()
    other = ("add_to_cart", {"dish_id": "D2114"})
    message = "one mysore masala dosa from Chaat Hub 1"
    look = ("search_restaurants", {"query": "mysore masala dosa", "then": "look"})
    turn = await user.send(message, [look], [other], "It is not there.")
    assert (await user.call("view_cart"))["items"] == []
    assert "They want it from chaat hub 1" in turn.model.everything_shown()


async def test_a_call_orders_from_the_restaurant_they_name(genie):
    for name in ("Chaat Hub 1", "Sweet Corner 85"):
        message = f"one mysore masala dosa from {name}"
        turn = await genie().send(message, [MYSORE_DOSA], is_call=True)
        assert turn.cards[0]["cart"]["restaurant_name"] == name


async def test_egg_fried_rice_does_not_become_another_fried_rice(genie):
    user = genie(allergens=["egg"])
    search = ("search_restaurants", {"query": "fried rice", "then": "order"})
    await user.send("egg fried rice please", [search], "Not without egg.", is_call=True)
    assert (await user.call("view_cart"))["items"] == []


async def test_a_named_food_is_still_wanted_beside_one_to_avoid(genie):
    user = genie(allergens=["egg"])
    search = ("search_restaurants", {"query": "fried rice", "then": "order"})
    await user.send("egg fried rice, no peanuts", [search], "Not without egg.")
    assert (await user.call("view_cart"))["items"] == []


@pytest.mark.parametrize(
    ("message", "query"),
    [("mysore masala dosa please", "mysore masala dosa"), ("a dosa from Chaat Hub 1", "dosa")],
)
async def test_a_cuisine_nobody_named_cannot_hide_a_dish(genie, message, query):
    search = ("search_restaurants", {"query": query, "cuisine": "Chinese", "then": "look"})
    turn = await genie().send(message, [search], "Here it is.")
    assert "Dosa" in turn.model.everything_shown()
    assert "couldn't find" not in turn.text


async def test_a_cuisine_they_named_is_kept(genie):
    user = genie()
    search = ("search_restaurants", {"query": "paneer", "cuisine": "Chinese", "then": "order"})
    turn = await user.send("chinese paneer please", [search])
    assert "Chilli Paneer" in str(turn.cards)


async def test_code_never_adds_a_dish_with_the_food_to_avoid(genie):
    user = genie()
    search = ("search_restaurants", {"query": "paneer", "then": "order"})
    await user.send("something without paneer", [search], "What would you like?")
    assert (await user.call("view_cart"))["items"] == []


async def test_a_food_to_avoid_is_not_a_dish_they_want(genie):
    user = genie()
    search = ("search_restaurants", {"query": "dosa", "then": "order"})
    turn = await user.send("a dosa with no peanuts please", [search])
    assert card_types(turn) == ["preview"]


async def test_a_dish_nobody_sells_becomes_an_offer_and_never_an_order(genie):
    user = genie()
    search = ("search_restaurants", {"query": "mutton dosa", "then": "order"})
    turn = await user.send("a mutton dosa", [search])
    assert card_types(turn) == ["offer"]
    assert "couldn't find" in turn.text
    assert (await user.call("view_cart"))["items"] == []


async def test_choices_are_only_shown_to_someone_who_wants_them(genie):
    user = genie()
    turn = await user.send("a dosa", [search_for("offer")], [ADD_DOSA], [PREVIEW], is_call=True)
    assert card_types(turn) == ["preview"]


async def test_other_options_never_repeat_the_dish_in_the_cart(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send("dosa options", [search_for("offer")], is_call=True)
    assert "D0001" not in [dish["dish_id"] for dish in turn.cards[0]["dishes"]]


async def test_an_order_limit_sent_to_the_search_still_works(genie):
    user = genie()
    turn = await user.send("dosa options", [search_for("offer", max_total=400)], is_call=True)
    assert all(dish["price"] <= 400 for dish in turn.cards[0]["dishes"])


async def test_an_allergy_named_with_the_search_stays_in_the_cart(genie):
    user = genie()
    wish = [search_for("order", exclude_allergens=["dairy"])]
    await user.send("a dosa, no dairy", wish, is_call=True)
    assert "dairy" in (await user.call("view_cart"))["applied_allergens"]


async def test_an_allergy_is_saved_before_the_search_of_the_same_answer(genie):
    user = genie()
    calls = [search_for("order"), ("save_limits", {"exclude_allergens": ["dairy"]})]
    turn = await user.send("a dosa, no dairy", calls, is_call=True)
    assert turn.steps[0]["tool"] == "save_limits"
    assert "dairy" in (await user.call("view_cart"))["applied_allergens"]


async def test_a_full_cart_is_never_changed_by_a_search(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    await user.send("a dosa", [search_for("order")], "You have one already.", is_call=True)
    items = (await user.call("view_cart"))["items"]
    assert [(item["dish_id"], item["quantity"]) for item in items] == [("D0001", 1)]


async def test_a_wish_that_only_names_a_diet_needs_one_model_answer(genie):
    user = genie()
    wish = ("search_restaurants", {"diet": "jain", "then": "order"})
    turn = await user.send("jain food please", [wish])
    assert card_types(turn) == ["preview"]
    assert (await user.call("view_cart"))["applied_diets"] == ["jain"]


async def test_close_dishes_are_shown_at_once_when_nothing_fits(genie):
    user = genie(allergens=["egg"])
    wish = {"query": "egg fried rice", "then": "order", "close_cuisine": "Chinese"}
    turn = await user.send("egg fried rice please", [("search_restaurants", wish)])
    assert card_types(turn) == ["offer"]
    assert "couldn't find" in turn.text
    assert "egg" in turn.text
    assert (await user.call("view_cart"))["items"] == []


async def test_a_made_up_cuisine_is_left_to_the_model(genie):
    wish = {"query": "sushi", "then": "order", "close_cuisine": "Martian"}
    turn = await genie().send("sushi please", [("search_restaurants", wish)], "There is none.")
    assert "offer" not in card_types(turn)


async def test_a_missing_restaurant_is_always_said(genie):
    wish = {"query": "Spice House 7", "then": "order", "close_cuisine": "Chinese"}
    calls = [("search_restaurants", wish)]
    turn = await genie().send("order from Spice House 7", calls, "Did you mean Spice Kitchen 79?")
    assert "couldn't find a restaurant" in turn.text
    assert "offer" not in card_types(turn)


async def test_a_typed_wish_also_needs_one_model_answer(genie):
    user = genie()
    turn = await user.send("a dosa", [search_for("order")])
    assert len(turn.model.requests) == 1
    assert card_types(turn) == ["preview"]
    assert await count_orders(user) == 0


async def test_a_late_model_reply_gets_a_second_try(monkeypatch):
    tries = []

    async def read_reply(request):
        tries.append(request)
        if len(tries) == 1:
            await asyncio.sleep(30)
        return ModelReply("Second", [], "openai", cost_microdollars=5)

    monkeypatch.setattr("backend.agent.llm.LATE_SECONDS", 0.05)
    monkeypatch.setattr("backend.agent.llm.read_reply", read_reply)
    reply = await ask_openai(ModelRequest("", []))
    # Both tries are paid for.
    assert (reply.text, reply.cost_microdollars) == ("Second", 10)


async def test_a_failed_reply_is_not_tried_again_beside_the_backup(monkeypatch):
    async def fail(request):
        raise RuntimeError

    monkeypatch.setattr("backend.agent.llm.read_reply", fail)
    with pytest.raises(RuntimeError):
        await ask_openai(ModelRequest("", []))


TADKA_MENU = ("get_menu", {"restaurant_id": "R073"})
KADAI_PANEER = ("add_to_cart", {"dish_id": "D1815"})
BUTTER_MASALA = ("add_to_cart", {"dish_id": "D1819"})


async def test_less_spicy_never_becomes_a_dish_with_the_same_spice(genie):
    user = genie()
    await user.send("paneer butter masala", [BUTTER_MASALA], [PREVIEW])
    same_spice = ("add_to_cart", {"dish_id": "D1807", "show_order_note": "A milder dish."})
    milder = ("add_to_cart", {"dish_id": "D1809"})
    remove = {"dish_id": "D1819", "quantity": 0, "show_order_note": "A milder dish."}
    turn = await user.send(
        "swap the paneer for something less spicy",
        [TADKA_MENU, same_spice],
        [milder, ("update_cart_item", remove)],
    )
    assert "only spice 0 or less fits" in turn.model.everything_shown()
    assert [item["dish_id"] for item in turn.cards[0]["cart"]["items"]] == ["D1809"]
    assert turn.text == "A milder dish.\n\nThe total goes up from Rs 272 to Rs 341."


async def test_a_search_for_less_spicy_gets_the_limit_from_code(genie):
    user = genie()
    await user.send("kadai paneer", [KADAI_PANEER], [PREVIEW])
    search = ("search_restaurants", {"query": "paneer", "max_spice": 5, "min_spice": 4})
    turn = await user.send("something less spicy instead of this", [search], "Which one?", "Sorry.")
    sent = [call for call in turn.steps if call["tool"] == "search_restaurants"]
    assert sent and turn.found.sources
    searched = [
        dish
        for dish_id, dish in turn.found.dishes.items()
        if "restaurants" in turn.found.sources[dish_id]
    ]
    assert searched and all(dish["spice_level"] <= 3 for dish in searched)


async def test_a_swap_looks_at_the_same_restaurant_first(genie):
    user = genie()
    await user.send("paneer", [("add_to_cart", {"dish_id": "D1819"})], [PREVIEW])
    search = ("search_restaurants", {"query": "idli"})
    found = await user.call("search_restaurants", query="idli", max_spice=0)
    dish_id = found["restaurants"][0]["top_dishes"][0]["dish_id"]
    offer = ("offer_dishes", {"message": "Nothing milder there.", "dish_ids": [dish_id]})
    message = "swap the paneer for something less spicy"
    turn = await user.send(message, [search], [offer], [offer])
    assert "Their restaurant has milder dishes too. These fit: 1. Dal" in (
        turn.model.everything_shown()
    )
    assert card_types(turn) == ["offer"]


async def test_a_milder_wish_needs_the_menu_of_the_same_restaurant(genie):
    user = genie()
    await user.send("paneer", [BUTTER_MASALA], [PREVIEW])
    found = await user.call("search_restaurants", query="idli", max_spice=0)
    dish_id = found["restaurants"][0]["top_dishes"][0]["dish_id"]
    search = ("search_restaurants", {"query": "idli"})
    offer = ("offer_dishes", {"message": "Milder.", "dish_ids": [dish_id]})
    message = "i want something less spicy than this"
    turn = await user.send(message, [search], [offer], [TADKA_MENU], [offer])
    assert "you have not read its menu" in turn.model.everything_shown()


async def test_plain_rice_does_not_replace_a_curry(genie):
    user = genie()
    await user.send("paneer", [BUTTER_MASALA], [PREVIEW])
    rice = ("add_to_cart", {"dish_id": "D1806"})
    message = "swap the paneer for something less spicy"
    dal = ("add_to_cart", {"dish_id": "D1809"})
    remove = {"dish_id": "D1819", "quantity": 0, "show_order_note": "Dal is milder."}
    swap = [dal, ("update_cart_item", remove)]
    turn = await user.send(message, [TADKA_MENU, rice], "Nothing close is milder.", swap)
    shown = turn.model.everything_shown()
    assert "does not replace their dish" in shown and "These fit: 1. Dal Makhani (Regular)" in shown
    assert "Nothing close is milder" not in turn.text
    assert [item["dish_id"] for item in turn.cards[0]["cart"]["items"]] == ["D1809"]


async def test_rice_is_not_offered_in_place_of_a_curry(genie):
    user = genie()
    await user.send("dal", [("add_to_cart", {"dish_id": "D1807"})], [PREVIEW])
    found = {}
    for query in ("jeera rice", "dal makhani"):
        body = await user.call("search_restaurants", query=query, max_spice=0)
        found[query] = [dish for row in body["restaurants"] for dish in row["top_dishes"]]
    searches = [("search_restaurants", {"query": query}) for query in found]
    ids = [found["jeera rice"][0]["dish_id"], found["dal makhani"][0]["dish_id"]]
    offer = ("offer_dishes", {"message": "Milder ones.", "dish_ids": ids})
    turn = await user.send("swap the dal for something less spicy", searches, [offer])
    names = [dish["name"] for dish in turn.cards[0]["dishes"]]
    assert names and not any("Rice" in name for name in names)


async def test_a_new_wish_replaces_the_order_nobody_said_yes_to(genie):
    user = genie()
    await user.send("a curry", [BUTTER_MASALA], [PREVIEW])
    spicy = ("add_to_cart", {**KADAI_PANEER[1], "show_order_note": "This one is hot."})
    turn = await user.send("kuch teekha mangwa do", [spicy])
    assert [item["dish_id"] for item in turn.cards[0]["cart"]["items"]] == ["D1815"]
    assert turn.cards[0]["removed"] == ["1 x Paneer Butter Masala (Large)"]


async def test_a_dish_they_add_stays_beside_the_first(genie):
    user = genie()
    await user.send("a curry", [BUTTER_MASALA], [PREVIEW])
    turn = await user.send("also something spicy", [KADAI_PANEER], [PREVIEW])
    assert len(turn.cards[0]["cart"]["items"]) == 2


async def test_a_new_count_is_never_taken_for_a_yes(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    turn = await user.send("isko do kar do")
    assert turn.cards[0]["cart"]["items"][0]["quantity"] == 2
    # With more words the model reads it, and code checks what it did.
    three = ("update_cart_item", {"dish_id": "D0001", "quantity": 3})
    turn = await user.send("wait, make it three", [PREVIEW], [three], [PREVIEW])
    assert "named a new number of portions" in turn.model.everything_shown()
    assert turn.cards[0]["cart"]["items"][0]["quantity"] == 3


async def test_only_the_dish_they_name_is_removed(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    remove = ("update_cart_item", {"dish_id": "D0001", "quantity": 0})
    turn = await user.send("remove the biryani", [remove], "There is no biryani in your cart.")
    assert "no biryani in the cart" in turn.model.everything_shown()
    assert len((await user.call("view_cart"))["items"]) == 1


async def test_a_mysore_masala_dosa_is_not_a_masala_dosa(genie):
    user = genie()
    plain = await user.call("search_restaurants", query="masala dosa")
    dishes = [dish for row in plain["restaurants"] for dish in row["top_dishes"]]
    dosa = next(dish for dish in dishes if dish["name"].startswith("Masala Dosa"))
    search = ("search_restaurants", {"query": "masala dosa"})
    add = ("add_to_cart", {"dish_id": dosa["dish_id"]})
    turn = await user.send("one mysore masala dosa", [search], [add], "It is not there.")
    assert "They asked for Mysore Masala Dosa" in turn.model.everything_shown()
    assert (await user.call("view_cart"))["items"] == []


async def test_paneer_is_not_swapped_for_mutton(genie):
    user = genie()
    await user.send("kadai paneer", [KADAI_PANEER], [PREVIEW])
    menu = await user.call("get_menu", restaurant_id="R073")
    meat = next(dish for dish in menu["dishes"] if dish["name"].startswith("Rogan Josh"))
    swap = ("add_to_cart", {"dish_id": meat["dish_id"]})
    message = "swap the paneer for something less spicy"
    turn = await user.send(message, [swap], "Sorry.", "Nothing fits.")
    shown = turn.model.everything_shown()
    assert "this one is not. Pick a vegetarian one. These fit: 1. Paneer Butter Masala" in shown
    assert "Paneer" in (await user.call("view_cart"))["items"][0]["name"]


async def test_make_it_two_with_nothing_before_it_asks(genie):
    turn = await genie().send("make it two")
    assert (turn.text, turn.steps) == ("What do you feel like eating?", [])


async def test_a_dish_that_was_not_found_is_always_said(genie):
    user = genie(allergens=["egg"], city="Chennai")
    exact = ("search_restaurants", {"query": "egg fried rice"})
    others = ("search_restaurants", {"query": "veg hakka noodles"})
    found = await user.call("search_restaurants", query="veg hakka noodles")
    ids = [found["restaurants"][0]["top_dishes"][0]["dish_id"]]
    offer = ("offer_dishes", {"message": "Here are egg fried rice dishes.", "dish_ids": ids})
    turn = await user.send("egg fried rice please", [exact], [others], [offer])
    assert turn.text == "I couldn't find exactly that for you, but these come close."


async def test_no_price_limit_is_made_up(genie):
    user = genie()
    search = ("search_restaurants", {"query": "paneer", "max_price": 300})
    calls = [("save_limits", {"max_total": 300}), search]
    await user.send("paneer, not too expensive", calls, [BUTTER_MASALA], [PREVIEW])
    cart = await user.call("view_cart")
    assert (cart["max_total"], cart["warnings"]) == (None, [])
    turn = await user.send("make it two")
    assert turn.cards[0]["warnings"] == []


async def test_a_vague_wish_gets_a_question_without_a_model(genie):
    user = genie()
    user.context["cuisines_in_city"] = ["Chinese", "Desserts"]
    turn = await user.send("hi, something nice please")
    assert turn.cards == [{"type": "question", "choices": ["Chinese", "Desserts"]}]
    assert turn.text == "What do you feel like eating?"
    assert turn.steps == []
    later = await user.send("something nice", "Try a dosa.")
    assert "ask_user" not in [tool["name"] for tool in later.model.requests[0].tools]


async def test_nothing_is_milder_than_no_spice(genie):
    user = genie()
    await user.send("jeera rice", [("add_to_cart", {"dish_id": "D1806"})], [PREVIEW])
    offer = ("offer_dishes", {"message": "Milder", "dish_ids": ["D1809"], "portions": 1})
    turn = await user.send("make it less spicy", [TADKA_MENU, offer], "It has no spice already.")
    assert card_types(turn) == ["preview"] or card_types(turn) == []
    assert "nothing is milder" in turn.model.everything_shown()


async def test_medium_spicy_dishes_are_not_called_mild(genie):
    offer = {"message": "Two mild ideas.", "dish_ids": ["D0005", "D0006"], "portions": 1}
    menu = ("get_menu", {"restaurant_id": "R001"})
    turn = await genie().send("south indian ideas", [menu, ("offer_dishes", offer)])
    assert turn.text == "Here are some options."


async def test_a_yes_to_several_dishes_asks_which_one(genie):
    user = genie()
    menu = ("get_menu", {"restaurant_id": "R001"})
    offer = {"message": "Some ideas.", "dish_ids": ["D0001", "D0005"], "portions": 1}
    await user.send("south indian ideas", [menu, ("offer_dishes", offer)])
    for expected in ("Which one?", "Tap the one you want"):
        turn = await user.send("yes")
        assert turn.text.startswith(expected)
        assert card_types(turn) == ["offer"]
    assert (await user.call("view_cart"))["items"] == []


async def test_a_yes_to_an_open_question_gets_the_question_again(genie):
    user = genie()
    ask = ("ask_user", {"question": "What would you like to eat?", "choices": ["Dessert"]})
    await user.send("feed me", [ask])
    turn = await user.send("yes")
    assert turn.text == "What would you like to eat?"
    assert turn.cards == [{"type": "question", "choices": ["Dessert"]}]


async def test_a_yes_to_an_idea_still_goes_to_the_model(genie):
    user = genie()
    await user.send("pizza", "There is no pizza. Shall I look for a paratha?")
    turn = await user.send("yes", [("add_to_cart", {"dish_id": "D1803"})], [PREVIEW])
    assert card_types(turn) == ["preview"]


async def test_a_dish_is_taken_out_before_anything_else_happens(genie):
    user = genie()
    await user.send("kadai paneer and jeera rice", [KADAI_PANEER, BUTTER_MASALA], [PREVIEW])
    offer = {"message": "Pick one.", "dish_ids": ["D1812"], "portions": 1}
    turn = await user.send(
        "kadai paneer hata do, kuch aur chatpata add karo",
        [TADKA_MENU, ("offer_dishes", offer)],
    )
    assert turn.steps[0]["tool"] == "update_cart_item"
    items = (await user.call("view_cart"))["items"]
    assert [item["dish_id"] for item in items] == ["D1819"]
    assert "Taken out of the cart just now" in turn.model.everything_shown()


async def test_genie_says_that_one_order_means_one_restaurant(genie):
    user = genie()
    await user.send("jeera rice", [("add_to_cart", {"dish_id": "D1806"})], [PREVIEW])
    dosa_place = ("get_menu", {"restaurant_id": "R085"})
    offer = {"message": "No dosa here.", "dish_ids": ["D1807"], "portions": 1}
    turn = await user.send(
        "also add a masala dosa", [dosa_place, TADKA_MENU, ("offer_dishes", offer)]
    )
    assert "Masala Dosa is not at Tadka Cafe 73" in turn.text
    offered = {dish["restaurant_name"] for dish in turn.cards[0]["dishes"]}
    assert offered == {"Tadka Cafe 73", "Sweet Corner 85"}


async def test_genie_does_not_say_same_restaurant_about_another_one(genie):
    user = genie()
    await user.send("jeera rice", [("add_to_cart", {"dish_id": "D1806"})], [PREVIEW])
    text = "No thali today. Here are close options from the restaurant in your cart."
    offer = {"message": text, "dish_ids": ["D2101"], "portions": 1}
    menu = ("get_menu", {"restaurant_id": "R085"})
    turn = await user.send("a thali too", [menu, ("offer_dishes", offer)])
    assert turn.text.startswith("No thali today.\n\nOne order comes from one restaurant")


async def test_did_you_mean_always_comes_with_the_names(genie):
    search = ("search_restaurants", {"query": "Spice House 7"})
    turn = await genie().send("order from Spice House 7", [search], "Did you mean one of these?")
    names = turn.cards[0]["choices"]
    assert "Spice Kitchen 79" in names

    ask = ("ask_user", {"question": "Did you mean one of these?", "choices": [names[0], "Xyz 9"]})
    turn = await genie().send("order from Spice House 7", [search], [ask])
    assert turn.cards == [{"type": "question", "choices": [names[0]]}]


async def test_an_order_shown_again_does_not_repeat_what_was_removed(genie):
    user = genie()
    await user.send("two dishes", [KADAI_PANEER, BUTTER_MASALA], [PREVIEW])
    remove = ("update_cart_item", {"dish_id": "D1815", "quantity": 0})
    turn = await user.send("remove the kadai paneer", [remove], [PREVIEW])
    assert turn.cards[0]["removed"] == ["1 x Kadai Paneer (Regular)"]
    turn = await user.send("what is in my cart?", "One paneer butter masala.")
    assert turn.cards[0]["removed"] == []


async def test_a_cleared_cart_is_told_once(genie):
    user = genie()
    await user.send("a dosa", [ADD_DOSA], [PREVIEW])
    user.chat.pending = None
    await user.send("nahi cancel kar do", [("clear_cart", {})])
    assert (await user.send("haan")).text == "Aapka cart ab khaali hai."


async def test_warnings_are_in_the_language_of_the_chat(genie):
    user = genie(budget=100)
    turn = await user.send("mujhe ek dosa chahiye", [ADD_DOSA], [PREVIEW])
    assert "usual budget Rs 100 se zyada" in turn.cards[0]["warnings"][0]
