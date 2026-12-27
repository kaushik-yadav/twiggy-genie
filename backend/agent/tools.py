import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken
from mcp.types import Tool

from backend.mcp_server import mcp_server

TIMEOUT_SECONDS = 30
# The model never gets this tool. Only code calls it, after the user's yes.
PLACE_ORDER = "place_order"

IN_THEIR_LANGUAGE = "In Hinglish if their latest message is Hindi or Hinglish"

ASK_USER = {
    "name": "ask_user",
    "description": "Ask the user one short question, only when there is nothing to search on or "
    "refer to. This ends your turn.",
    "parameters": {
        "type": "object",
        "properties": {
            "question": {"type": "string"},
            "choices": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 4,
                "description": "Short answers the user can tap",
            },
        },
        "required": ["question", "choices"],
        "additionalProperties": False,
    },
}
OFFER_DISHES = {
    "name": "offer_dishes",
    "description": "Show the user 1 to 5 dishes to choose from, without changing the cart. This "
    "ends your turn.",
    "parameters": {
        "type": "object",
        "properties": {
            "message": {
                "type": "string",
                "description": f"One or two sentences above the dishes. {IN_THEIR_LANGUAGE}",
            },
            "dish_ids": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 5,
                "description": "Ids from a search or menu in this turn. Different dishes, not "
                "sizes of one dish. Prefer the restaurant in the cart",
            },
            "portions": {
                "type": "integer",
                "minimum": 1,
                "description": "How many portions they want, so the price limit is checked",
            },
        },
        "required": ["message", "dish_ids", "portions"],
        "additionalProperties": False,
    },
}
NOTE_FOR_USER = {
    "type": "string",
    "description": "One short, complete sentence shown above the order, starting with the dish or "
    "with 'This is', saying why it fits what they asked. "
    f"Do not repeat the price or ask for a yes. {IN_THEIR_LANGUAGE}",
}
SHOW_ORDER = "show_order_note"
SHOW_ORDER_NOTE = {
    "type": "string",
    "description": "Send it with your last change to the cart, in place of preview_order. The "
    f"order is then shown for the user's yes. {NOTE_FOR_USER['description']}",
}

# The model decides with the search, so it is not asked again after it.
AFTER_SEARCH = {
    "then": {
        "type": "string",
        "enum": ["offer", "order", "look"],
        "description": "What happens with the results. order: the best match goes into an empty "
        "cart and is shown for their yes. Use it when they want food and the query or the filters "
        "say what. offer: the best matches are shown to choose from. Use it only when they ask to "
        "see options, more options or ideas. 'Get me something light' asks for one dish, not for "
        "options. look: slow, because you read the results first and then add the dish that fits. "
        "Only for what the query and the filters cannot say, such as 'something light' or "
        "'something from Dosa Cafe', and for two different dishes.",
    },
    "portions": {"type": "integer", "minimum": 1, "description": "How many they want"},
    "close_cuisine": {
        "type": "string",
        "description": "The one of cuisines_in_city that is closest to what they want. If "
        "nothing fits, dishes from it are shown at once, so you are not asked again",
    },
}

# Left out to save tokens, or because the model has no use for them.
HIDDEN_FROM_MODEL = {
    "confirmation_id", "expires_at", "next_step", "summary", "open_hours", "price_band",
    "timeline", "prep_minutes", "jain_friendly", "distance_km", "placed_at", "delivery_address",
}  # fmt: skip


@dataclass
class ToolResult:
    ok: bool
    body: dict

    @property
    def error_code(self) -> str | None:
        return None if self.ok else self.body["error"]["code"]

    @property
    def error_message(self) -> str:
        return self.body["error"]["message"]

    @property
    def placed_order_id(self) -> str | None:
        """Set when a confirmation id was refused because it already placed an order."""
        details = {} if self.ok else self.body["error"].get("details")
        return details.get("order_id") if isinstance(details, dict) else None


def failed(code: str, message: str) -> ToolResult:
    return ToolResult(False, {"error": {"code": code, "message": message}})


def trim_for_model(value: object) -> object:
    """Drop hidden fields and empty values from a tool result."""
    if isinstance(value, list):
        return [trim_for_model(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {
        key: trim_for_model(item)
        for key, item in value.items()
        if key not in HIDDEN_FROM_MODEL and item not in (None, [], {})
    }


def text_for_model(result: ToolResult) -> str:
    return json.dumps(trim_for_model(result.body), ensure_ascii=False)


class TwiggyTools:
    """Genie's own connection to the MCP server, as one user."""

    def __init__(self, client: Client, tools: list[Tool]):
        self.client = client
        self.tools = {tool.name: tool for tool in tools}

    def needs_yes(self, name: str) -> bool:
        """Tools marked destructive wait for the user's yes."""
        tool = self.tools.get(name)
        return bool(tool and tool.annotations and tool.annotations.destructive_hint)

    def list_for_model(self, can_ask: bool) -> list[dict]:
        listed = []
        for name, tool in self.tools.items():
            if name == PLACE_ORDER:
                continue
            parameters = dict(tool.input_schema)
            if name == "preview_order":
                properties = {**parameters.get("properties", {}), "note": NOTE_FOR_USER}
                parameters = {**parameters, "properties": properties, "required": ["note"]}
            if name in ("add_to_cart", "update_cart_item"):
                properties = {**parameters["properties"], SHOW_ORDER: SHOW_ORDER_NOTE}
                parameters = {**parameters, "properties": properties}
            if name == "search_restaurants":
                properties = {**parameters["properties"], **AFTER_SEARCH}
                parameters = {
                    **parameters,
                    "properties": properties,
                    "required": ["then", "close_cuisine"],
                }
            description = tool.description or ""
            if name == "clear_cart":
                # Genie takes back an allergy with remove_allergy, which keeps the cart.
                description = "Empty the cart and forget the diet and price limit named in chat."
                parameters = {"type": "object", "properties": {}}
            if name == "add_to_cart":
                description += " replace_cart asks the user first."
            listed.append({"name": name, "description": description, "parameters": parameters})
        listed.append(OFFER_DISHES)
        if can_ask:
            listed.append(ASK_USER)
        return listed

    async def call(self, name: str, arguments: dict) -> ToolResult:
        try:
            result = await self.client.call_tool(name, arguments)
        except Exception:
            return failed("NO_ANSWER", "Twiggy did not answer. Try once more.")
        if result.is_error:
            return ToolResult(False, json.loads(result.content[0].text))
        return ToolResult(True, result.structured_content)


# The tools only change with a new version of the site, so one list serves every message.
listed_tools: dict[str, list[Tool]] = {}


@asynccontextmanager
async def connect_own_tools(user_id: str) -> AsyncIterator[TwiggyTools]:
    """The same MCP server without the network in between. Only our own code names the user."""
    access = AccessToken(token="", client_id=user_id, subject=user_id, scopes=[])
    previous = auth_context_var.set(AuthenticatedUser(access))
    try:
        async with Client(mcp_server) as client:
            yield await read_tools(client, "own")
    finally:
        auth_context_var.reset(previous)


async def read_tools(client: Client, server: str) -> TwiggyTools:
    if server not in listed_tools:
        listed_tools[server] = (await client.list_tools()).tools
    return TwiggyTools(client, listed_tools[server])


@asynccontextmanager
async def connect_tools(url: str, token: str) -> AsyncIterator[TwiggyTools]:
    """Over the network with a token, as every other assistant does."""
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=TIMEOUT_SECONDS) as http:
        async with Client(streamable_http_client(url, http_client=http)) as client:
            yield await read_tools(client, url)
