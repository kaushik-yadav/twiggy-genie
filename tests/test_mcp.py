import asyncio
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import update

from backend.mcp_tools import TOOLS
from backend.models import AccessToken, Confirmation, utc_now
from backend.services.accounts import hash_token
from tests.mcp_helpers import connect
from tests.test_cart import (
    CHICKEN_DISH,
    CLOSED_RESTAURANT_DISH,
    MUMBAI_DISH,
    OTHER_RESTAURANT_DISH,
    PEANUT_DISH,
    VEG_DISH,
)

REQUIRED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
LIST_TOOLS = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def mcp_url(server_url):
    return f"{server_url}/mcp"


@pytest.mark.parametrize("mode", ["legacy", "auto"])
async def test_old_and_new_clients_can_order(mcp_url, get_token, mode):
    async with connect(mcp_url, get_token(), mode) as user:
        found = await user.call("search_restaurants", query="paneer", limit=3)
        assert found["restaurants"]
        await user.call("add_to_cart", dish_id=VEG_DISH, quantity=1)
        cart = await user.call("update_cart_item", dish_id=VEG_DISH, quantity=2)
        assert cart["total"] == 686
        preview = await user.call("preview_order")
        placed = await user.call("place_order", confirmation_id=preview["confirmation_id"])
        assert placed["status"] == "placed"
        order_id = placed["order"]["order_id"]
        assert (await user.call("track_order"))["order_id"] == order_id
        assert (await user.call("cancel_order", order_id=order_id))["status"] == "CANCELLED"
        assert (await user.call("view_cart"))["items"] == []


async def test_tools_have_typed_inputs_and_outputs(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        tools = (await user.client.list_tools()).tools
    assert REQUIRED_TOOLS <= {tool.name for tool in tools}
    for tool in tools:
        assert tool.description
        assert tool.input_schema["type"] == "object"
        assert tool.input_schema["additionalProperties"] is False
        assert tool.output_schema["properties"]


def test_every_argument_is_described():
    for tool in TOOLS.values():
        for field in tool.input_model.model_fields.values():
            assert field.description


def find_schema_keys(schema: object) -> set[str]:
    if isinstance(schema, list):
        return set().union(*(find_schema_keys(item) for item in schema))
    if not isinstance(schema, dict):
        return set()
    return set(schema).union(*(find_schema_keys(value) for value in schema.values()))


def test_number_limits_use_json_schema_keywords():
    for tool in TOOLS.values():
        assert not find_schema_keys(tool.input_model.model_json_schema()) & {"gt", "ge", "lt", "le"}
    max_total = TOOLS["preview_order"].input_model.model_json_schema()["properties"]["max_total"]
    assert max_total["anyOf"][0] == {"minimum": 1, "maximum": 1_000_000, "type": "integer"}


def test_the_diets_are_listed_for_assistants():
    diet = TOOLS["get_menu"].input_model.model_json_schema()["properties"]["diet"]
    assert diet["anyOf"][0]["enum"] == ["veg", "jain", "eggetarian", "nonveg", "vegan"]


def test_clients_are_told_which_tools_need_care():
    risky = {name for name, tool in TOOLS.items() if tool.annotations.destructive_hint}
    read_only = {name for name, tool in TOOLS.items() if tool.annotations.read_only_hint}
    assert risky == {"place_order", "cancel_order", "clear_cart", "remove_allergy"}
    assert read_only == {"view_cart", "track_order"}


def test_no_tool_accepts_an_address():
    for tool in TOOLS.values():
        fields = " ".join(tool.input_model.model_fields)
        assert "address" not in fields and "city" not in fields


@pytest.mark.parametrize("header", [None, "Bearer", "Bearer wrong", "Basic abc", "wrong"])
def test_a_bad_token_gets_401(mcp_url, header):
    headers = MCP_HEADERS | ({"Authorization": header} if header else {})
    response = httpx.post(mcp_url, json=LIST_TOOLS, headers=headers)
    assert response.status_code == 401
    assert "bearer" in response.headers["www-authenticate"].lower()


def test_a_web_session_is_not_an_mcp_token(mcp_url, sign_up):
    session = sign_up().cookies["twiggy_session"]
    headers = MCP_HEADERS | {"Authorization": f"Bearer {session}"}
    assert httpx.post(mcp_url, json=LIST_TOOLS, headers=headers).status_code == 401


def test_expired_and_revoked_tokens_get_401(mcp_url, sign_up, db):
    client = sign_up()
    expired, revoked = (client.post("/api/tokens", json={}).json() for _ in range(2))
    is_expired = AccessToken.token_hash == hash_token(expired["token"])
    db.execute(update(AccessToken).where(is_expired).values(expires_at=utc_now()))
    db.commit()
    client.delete(f"/api/tokens/{revoked['id']}")
    for token in (expired["token"], revoked["token"]):
        headers = MCP_HEADERS | {"Authorization": f"Bearer {token}"}
        assert httpx.post(mcp_url, json=LIST_TOOLS, headers=headers).status_code == 401


async def test_a_token_made_on_the_website_works(mcp_url, sign_up):
    token = sign_up(diet="veg").post("/api/tokens", json={}).json()["token"]
    async with connect(mcp_url, token) as user:
        assert (await user.error("add_to_cart", dish_id=CHICKEN_DISH))["code"] == "DIET_CONFLICT"


async def test_simultaneous_users_never_see_each_other(mcp_url, get_token):
    async def order(token, quantity):
        async with connect(mcp_url, token) as user:
            await user.call("add_to_cart", dish_id=VEG_DISH, quantity=quantity)
            carts = [await user.call("view_cart") for _ in range(3)]
            return [cart["items"][0]["quantity"] for cart in carts]

    quantities = range(1, 6)
    tokens = [get_token() for _ in quantities]
    results = await asyncio.gather(*map(order, tokens, quantities))
    assert results == [[quantity] * 3 for quantity in quantities]


async def test_another_users_ids_do_not_work(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as owner, connect(mcp_url, get_token()) as thief:
        for user in (owner, thief):
            await user.call("add_to_cart", dish_id=VEG_DISH)
        confirmation_id = (await owner.call("preview_order"))["confirmation_id"]
        stolen = await thief.error("place_order", confirmation_id=confirmation_id)
        assert stolen["code"] == "CONFIRMATION_INVALID"
        placed = await owner.call("place_order", confirmation_id=confirmation_id)
        order_id = placed["order"]["order_id"]
        for tool in ("track_order", "cancel_order"):
            assert (await thief.error(tool, order_id=order_id))["code"] == "ORDER_NOT_FOUND"


@pytest.mark.parametrize(
    ("profile", "dish_id", "code"),
    [
        ({"diet": "veg"}, CHICKEN_DISH, "DIET_CONFLICT"),
        ({"allergens": ["peanut"]}, PEANUT_DISH, "ALLERGEN_CONFLICT"),
        ({}, CLOSED_RESTAURANT_DISH, "RESTAURANT_CLOSED"),
        ({}, MUMBAI_DISH, "OUT_OF_DELIVERY_AREA"),
        ({}, "D9999", "DISH_NOT_FOUND"),
    ],
)
async def test_unsafe_dishes_are_refused(mcp_url, get_token, profile, dish_id, code):
    async with connect(mcp_url, get_token(**profile)) as user:
        assert (await user.error("add_to_cart", dish_id=dish_id))["code"] == code
        assert (await user.call("view_cart"))["items"] == []


async def test_place_order_needs_a_live_confirmation(mcp_url, get_token, db):
    async with connect(mcp_url, get_token()) as user:
        await user.call("add_to_cart", dish_id=VEG_DISH)
        assert (await user.error("place_order"))["code"] == "INVALID_INPUT"
        assert (await user.error("place_order", confirmation_id=""))["code"] == "INVALID_INPUT"
        for fake in ("yes", "conf_123"):
            error = await user.error("place_order", confirmation_id=fake)
            assert error["code"] == "CONFIRMATION_INVALID"

        expired = (await user.call("preview_order"))["confirmation_id"]
        past = utc_now() - timedelta(seconds=1)
        db.execute(update(Confirmation).where(Confirmation.id == expired).values(expires_at=past))
        db.commit()
        error = await user.error("place_order", confirmation_id=expired)
        assert error["code"] == "CONFIRMATION_EXPIRED"

        outdated = (await user.call("preview_order"))["confirmation_id"]
        await user.call("update_cart_item", dish_id=VEG_DISH, quantity=2)
        error = await user.error("place_order", confirmation_id=outdated)
        assert error["code"] == "PREVIEW_OUTDATED"

        valid = (await user.call("preview_order"))["confirmation_id"]
        await user.call("place_order", confirmation_id=valid)
        error = await user.error("place_order", confirmation_id=valid)
        assert error["code"] == "CONFIRMATION_USED"


async def test_large_orders_are_confirmed_twice(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        await user.call("add_to_cart", dish_id=VEG_DISH, quantity=6)
        preview = await user.call("preview_order")
        assert preview["needs_second_confirmation"] is True
        first = await user.call("place_order", confirmation_id=preview["confirmation_id"])
        assert (first["status"], first["order"]) == ("needs_second_confirmation", None)
        assert (await user.error("track_order"))["code"] == "ORDER_NOT_FOUND"
        second = await user.call("place_order", confirmation_id=first["confirmation_id"])
        assert (second["status"], second["order"]["total"]) == ("placed", 2058)


async def test_a_price_limit_blocks_the_preview(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        await user.call("add_to_cart", dish_id=VEG_DISH)
        error = await user.error("preview_order", max_total=300)
        assert (error["code"], error["details"]["total"]) == ("OVER_LIMIT", 343)
        # Leaving the limit out does not get around it, but the user may raise it.
        assert (await user.error("preview_order"))["code"] == "OVER_LIMIT"
        assert (await user.call("preview_order", max_total=350))["confirmation_id"]
        await user.call("clear_cart")
        assert (await user.call("view_cart"))["max_total"] is None


async def test_a_second_restaurant_needs_replace_cart(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        await user.call("add_to_cart", dish_id=VEG_DISH)
        error = await user.error("add_to_cart", dish_id=OTHER_RESTAURANT_DISH)
        assert error["code"] == "DIFFERENT_RESTAURANT"
        cart = await user.call("add_to_cart", dish_id=OTHER_RESTAURANT_DISH, replace_cart=True)
        assert [line["dish_id"] for line in cart["items"]] == [OTHER_RESTAURANT_DISH]


@pytest.mark.parametrize(
    ("tool", "arguments", "field"),
    [
        ("search_restaurants", {"allergies": ["peanut"]}, "allergies"),
        ("search_restaurants", {"max_price": -1}, "max_price"),
        ("search_restaurants", {"diet": "keto"}, "diet"),
        ("add_to_cart", {"dish_id": VEG_DISH, "quantity": 0}, "quantity"),
        ("add_to_cart", {"dish_id": VEG_DISH, "quantity": 51}, "quantity"),
        ("add_to_cart", {"dish_id": VEG_DISH, "quantity": 1.5}, "quantity"),
        ("add_to_cart", {"dish_id": "D0001\x00"}, "dish_id"),
        ("add_to_cart", {}, "dish_id"),
        ("preview_order", {"max_total": True}, "max_total"),
        ("preview_order", {"delivery_address": "221B Baker Street"}, "delivery_address"),
        ("view_cart", {"user_id": "someone"}, "user_id"),
    ],
)
async def test_bad_arguments_are_named(mcp_url, get_token, tool, arguments, field):
    async with connect(mcp_url, get_token()) as user:
        error = await user.error(tool, **arguments)
        assert error["code"] == "INVALID_INPUT"
        assert [problem["field"] for problem in error["details"]] == [field]
        # An allergy may have been lost only when something besides a known field was sent.
        assert ("allergy" in error["message"]) == (field != "max_total")


@pytest.mark.parametrize("field", ["exclude_allergens", "allergies", "special_instructions"])
async def test_an_allergy_sent_to_the_wrong_tool_says_how_to_save_it(mcp_url, get_token, field):
    async with connect(mcp_url, get_token()) as user:
        for tool in ("preview_order", "update_cart_item"):
            error = await user.error(tool, **{field: ["peanut"]})
            assert "save it with save_limits" in error["message"]
        error = await user.error("clear_cart", **{field: ["peanut"]})
        assert "Clear the cart first" in error["message"]


async def test_limits_can_be_saved_before_any_search(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        cart = await user.call("save_limits", exclude_allergens=["peanuts"], max_total=300)
        assert (cart["applied_allergens"], cart["max_total"]) == (["peanut"], 300)
        assert (await user.error("add_to_cart", dish_id="D0010"))["code"] == "ALLERGEN_CONFLICT"
        await user.call("add_to_cart", dish_id=VEG_DISH)
        assert (await user.error("preview_order"))["code"] == "OVER_LIMIT"
        cart = await user.call("save_limits", remove_price_limit=True)
        assert (cart["applied_allergens"], cart["max_total"]) == (["peanut"], None)
        assert (await user.call("preview_order"))["confirmation_id"]


async def test_an_allergy_named_in_chat_can_be_taken_back_without_losing_the_cart(
    mcp_url, get_token
):
    async with connect(mcp_url, get_token(allergens=["soy"])) as user:
        await user.call("save_limits", exclude_allergens=["lactose", "peanuts"], max_total=900)
        await user.call("add_to_cart", dish_id=VEG_DISH)
        preview = await user.call("preview_order")
        cart = await user.call("remove_allergy", allergens=["lactose"])
        assert (cart["applied_allergens"], cart["max_total"]) == (["peanut", "soy"], 900)
        assert [line["dish_id"] for line in cart["items"]] == [VEG_DISH]
        # The older preview was made under other limits.
        await user.error("place_order", confirmation_id=preview["confirmation_id"])
        assert (await user.error("remove_allergy", allergens=["soy"]))["code"] == "SAVED_IN_ACCOUNT"
        assert (await user.error("remove_allergy", allergens=["egg"]))["code"] == "NOT_AVOIDED"
        # Close to both almond and salmon, so guessing could take back too much.
        assert (await user.error("remove_allergy", allergens=["almon"]))["code"] == "NOT_CLEAR"
        assert (await user.error("remove_allergy", allergens=[]))["code"] == "INVALID_INPUT"


async def test_a_new_price_limit_cancels_an_older_preview(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        await user.call("add_to_cart", dish_id=VEG_DISH)
        preview = await user.call("preview_order")
        await user.call("save_limits", max_total=100)
        error = await user.error("place_order", confirmation_id=preview["confirmation_id"])
        assert error["code"] == "CONFIRMATION_INVALID"


async def test_a_price_limit_in_the_wrong_field_is_pointed_out(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        assert "max_total" in (await user.error("preview_order", budget=300))["message"]


async def test_filler_words_are_not_searched_for(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        everything = await user.call("search_restaurants")
        filled = await user.call("search_restaurants", query="null", cuisine="Any", diet="none")
        assert filled["restaurants"] == everything["restaurants"]


async def test_a_wrong_order_id_does_not_sound_like_no_order(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        assert "no orders yet" in (await user.error("track_order"))["message"]
        assert "latest one" in (await user.error("track_order", order_id="latest"))["message"]


async def test_the_list_of_bad_arguments_is_capped(mcp_url, get_token):
    unknown = {f"field_{number}": 1 for number in range(100)}
    async with connect(mcp_url, get_token()) as user:
        assert len((await user.error("view_cart", **unknown))["details"]) == 20


def test_browser_clients_may_connect_but_still_need_a_token(mcp_url):
    origin = {"Origin": "https://example.com"}
    preflight = origin | {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,mcp-protocol-version",
    }
    assert httpx.options(mcp_url, headers=preflight).status_code == 200
    api_answer = httpx.options(mcp_url.replace("/mcp", "/api/me"), headers=preflight)
    assert api_answer.status_code == 404
    assert "access-control-allow-origin" not in api_answer.headers
    response = httpx.post(mcp_url, json=LIST_TOOLS, headers=MCP_HEADERS | origin)
    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == "*"


def test_unreadable_json_uses_the_shared_error_format(new_client):
    headers = {"Content-Type": "application/json"}
    response = new_client().post("/api/eval/token", content="[" * 100_000, headers=headers)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BAD_REQUEST"


async def test_unused_arguments_may_be_null(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        empty = {"cuisine": "", "diet": "", "exclude_allergens": None, "limit": None}
        assert (await user.call("search_restaurants", query="paneer", **empty))["restaurants"]


async def test_unknown_tools_and_crashes_are_readable(mcp_url, get_token, monkeypatch):
    async with connect(mcp_url, get_token()) as user:
        assert (await user.error("drop_tables"))["code"] == "UNKNOWN_TOOL"
        monkeypatch.setattr("backend.mcp_tools.carts.get_cart", lambda *args, **options: 1 / 0)
        error = await user.error("view_cart")
        assert error == {"code": "SERVER_ERROR", "message": "Something went wrong.", "details": {}}


def test_the_endpoint_never_holds_a_connection_open(mcp_url, get_token):
    headers = {"Accept": "text/event-stream", "Authorization": f"Bearer {get_token()}"}
    assert httpx.get(mcp_url, headers=headers, timeout=5).status_code == 405


async def test_the_cart_says_when_it_cannot_be_ordered(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        assert (await user.call("view_cart"))["problems"] == ["The cart is empty."]
        cart = await user.call("add_to_cart", dish_id=VEG_DISH)
        assert cart["problems"] == []
        cart = await user.call("save_limits", max_total=100)
        assert "above the limit of Rs 100" in cart["problems"][0]


async def test_a_price_limit_cannot_be_set_and_removed_at_once(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        error = await user.error("save_limits", max_total=200, remove_price_limit=True)
        assert error["code"] == "INVALID_INPUT"


async def test_no_onion_allows_only_jain_friendly_dishes(mcp_url, get_token):
    async with connect(mcp_url, get_token()) as user:
        cart = await user.call("save_limits", exclude_allergens=["onion", "garlic"])
        assert "Only Jain-friendly" in cart["warnings"][0]
        error = await user.error("add_to_cart", dish_id=VEG_DISH)
        assert "may contain" in error["message"]
        menu = await user.call("get_menu", restaurant_id="R001")
        assert all(dish["jain_friendly"] == dish["can_order"] for dish in menu["dishes"])


async def test_a_diet_saved_in_the_account_cannot_be_dropped(mcp_url, get_token):
    async with connect(mcp_url, get_token(diet="veg")) as user:
        error = await user.error("save_limits", remove_diet=True)
        assert error["code"] == "SAVED_IN_ACCOUNT"
