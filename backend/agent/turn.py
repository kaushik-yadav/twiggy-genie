import re
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from backend.agent import cards
from backend.agent.dish_wishes import (
    drop_false_mild,
    drop_other_foods,
    is_poor_swap,
    kind_of,
    list_named,
    says_none,
)
from backend.agent.found_dishes import FoundDishes
from backend.agent.guard import find_problem
from backend.agent.llm import Entry, Message, ModelReply, ModelRequest, ask_model
from backend.agent.menu_words import find_restaurants, is_on_menu
from backend.agent.phrases import Phrases, Script
from backend.agent.scope import Scope, find_food_part
from backend.agent.tools import PLACE_ORDER, ToolResult, TwiggyTools
from backend.models import Chat
from backend.services.words import split_words

# Enough for an order with ten different dishes.
MAX_TOOL_CALLS = 16
CART_TOOLS = {
    "add_to_cart", "update_cart_item", "view_cart", "clear_cart", "save_limits", "remove_allergy"
}  # fmt: skip


Emit = Callable[[dict], Awaitable[None]]
AskModel = Callable[[ModelRequest], Awaitable[ModelReply]]
FindFoodPart = Callable[[str, str], Awaitable[Scope]]


@dataclass
class Usage:
    tool_calls: int = 0
    cost_microdollars: int = 0
    providers: list[str] = field(default_factory=list)

    def add(self, reply: ModelReply) -> None:
        self.cost_microdollars += reply.cost_microdollars
        if reply.provider not in self.providers:
            self.providers.append(reply.provider)


def is_amount(value: object) -> bool:
    """True for a real number of rupees. In Python, True also counts as an int."""
    return isinstance(value, int) and not isinstance(value, bool)


def read_count(value: object) -> int:
    """A quantity from the model. The server checks it properly later."""
    return value if isinstance(value, int) and value > 0 else 1


# 'Not from Chaat Hub 1' names a restaurant they do not want.
WANTS_ELSEWHERE = re.compile(
    r"\b(?:not|except|other than|another|instead of|different|else|nahi|nahin|alawa|siva)\b"
    r"|n['’]t\b|नहीं|अलावा"
)


class Turn:
    """One message to Genie: what is known, what was said, and the tools."""

    def __init__(
        self,
        chat: Chat,
        context: dict | Awaitable[dict],
        tools: TwiggyTools,
        emit: Emit,
        ask: AskModel = ask_model,
        find_food: FindFoodPart = find_food_part,
        script: Script = "hinglish",
        is_call: bool = False,
    ):
        self.chat = chat
        self.is_call = is_call
        self.context = context
        self.tools = tools
        self.emit = emit
        self.ask = ask
        self.find_food = find_food
        self.script = script
        self.usage = Usage()
        self.can_ask = not chat.asked_last_turn
        self.asked = False
        self.finished = False
        self.was_cleared = False
        # Nothing in the message was about food.
        self.was_refused = False
        self.text = ""
        self.cards: list[dict] = []
        self.steps: list[dict] = []
        self.found = FoundDishes()
        # For the whole order, and for one dish in a search.
        self.price_limit: int | None = None
        self.dish_limit: int | None = None
        self.tracked_order: dict | None = None
        # Set when they want something less spicy than what they have.
        self.spice_limit: int | None = None
        self.was_pointed_home = False
        self.was_told_count = False
        self.removed_ids: set[str] = set()
        self.cart: dict = {"items": []}
        self.items_before: list[dict] = []
        self.entries: list[Entry] = []
        self.message = ""
        self.said_before: list[str] = []
        self.phrases = Phrases()
        # Allergies the user's words do not name, and ones taken back with this yes.
        self.doubted: set[str] = set()
        self.taken_back: set[str] = set()

    async def say(self, text: str) -> None:
        """Show text written by our code, or text that was checked."""
        if not text:
            return
        if self.text:
            text = f"\n\n{text}"
        self.text += text
        await self.emit({"type": "text", "text": text})

    async def say_checked(self, text: str, instead: str) -> None:
        """Every word a model wrote for the user passes here."""
        problem = find_problem(text, self.known_status())
        await self.say(instead if problem else text)

    async def tell_missing_place(self, text: str) -> None:
        """'Did you mean Spice Kitchen 79?' must not hide that the place they named is not there."""
        if self.found.similar_names and not says_none(text):
            await self.say(self.phrases.get("no_such_place"))

    def known_status(self) -> str | None:
        """What a tool told this turn about the order."""
        return self.tracked_order["status"] if self.tracked_order else None

    async def show(self, card: dict) -> None:
        self.cards.append(card)
        await self.emit({"type": "card", "card": card})

    def note(self, text: str) -> None:
        self.entries.append(Message("note", text))

    async def use_tool(self, name: str, arguments: dict) -> ToolResult:
        """Call one MCP tool and show it in the trace."""
        self.usage.tool_calls += 1
        label = cards.describe_step(name, self.hide_strange_query(arguments))
        step = {"id": len(self.steps), "tool": name, "label": label}
        await self.emit({"type": "step_start", "step": step})
        started = time.perf_counter()
        result = await self.tools.call(name, arguments)
        step["ok"] = result.ok
        step["milliseconds"] = round((time.perf_counter() - started) * 1000)
        if not result.ok:
            # What follows the first sentence is advice for an assistant, not for the user.
            step["error"] = result.error_message.split(". ")[0].rstrip(".") + "."
        self.steps.append(step)
        await self.emit({"type": "step_end", "step": step})
        if result.ok and name in CART_TOOLS:
            self.cart = result.body
            await self.emit({"type": "cart", "cart": result.body})
        self.found.remember(name, arguments, result, self.message)
        self.remember_price_limits(name, arguments, result)
        return result

    def hide_strange_query(self, arguments: dict) -> dict:
        """The trace only shows a search in words from the menu or from the user."""
        said = set(split_words(" ".join([*self.said_before, self.message])))
        words = split_words(str(arguments.get("query") or ""))
        if all(word in said or (is_on_menu(word) and not word.isdigit()) for word in words):
            return arguments
        return {name: value for name, value in arguments.items() if name != "query"}

    def remember_price_limits(self, name: str, arguments: dict, result: ToolResult) -> None:
        if is_amount(arguments.get("max_price")):
            self.dish_limit = arguments["max_price"]
        if is_amount(arguments.get("max_total")):
            self.price_limit = arguments["max_total"]
        if result.ok and name == "save_limits":
            self.price_limit = result.body["max_total"]
            self.dish_limit = None

    async def load_cart(self) -> ToolResult:
        cart = await self.tools.call("view_cart", {})
        if cart.ok:
            self.cart = cart.body
            self.items_before = cart.body["items"]
            self.price_limit = cart.body["max_total"]
            await self.emit({"type": "cart", "cart": cart.body})
        return cart

    async def wait_for_yes(self, pending: dict, card: dict) -> None:
        """The id ties a yes to this card, so an old browser tab cannot answer a newer one."""
        ask_id = secrets.token_hex(8)
        self.finished = True
        self.chat.pending = {**pending, "ask_id": ask_id}
        await self.show({**card, "ask_id": ask_id})

    async def hold_order(self, confirmation_id: str, card: dict) -> None:
        """Show the order and wait. Only a yes to this card can place it."""
        arguments = {"confirmation_id": confirmation_id}
        await self.wait_for_yes({"action": PLACE_ORDER, "arguments": arguments, "card": card}, card)

    def last_answer(self) -> dict:
        answers = [entry for entry in self.chat.messages if entry["role"] == "assistant"]
        return answers[-1] if answers else {"text": "", "cards": []}

    def was_order_placed(self) -> bool:
        """True when an order was placed in this chat and nothing was offered since."""
        for entry in reversed(self.chat.messages):
            steps = entry.get("steps", [])
            if any(step["tool"] == PLACE_ORDER and step["ok"] for step in steps):
                return True
            if any(card["type"] != "order" for card in entry.get("cards", [])):
                return False
        return False

    def list_last_dishes(self) -> list[dict]:
        """From the newest answer that showed or named dishes."""
        for message in reversed(self.chat.messages):
            offers = [card for card in message.get("cards", []) if card["type"] == "offer"]
            if offers:
                return offers[-1]["dishes"]
            if message.get("named"):
                return message["named"]
        return []

    def list_shown_ids(self) -> set[str]:
        """Dishes in the last answer and in the cart, which 'something else' leaves out."""
        shown = {item["dish_id"] for item in self.items_before}
        for card in self.last_answer()["cards"]:
            shown |= {dish["dish_id"] for dish in card.get("dishes", [])}
        return shown

    def list_offered_before(self) -> dict[str, dict]:
        """Dishes shown or named earlier in this chat, by id."""
        dishes = []
        for message in self.chat.messages:
            dishes += message.get("named", [])
            for card in message.get("cards", []):
                dishes += card.get("dishes", [])
        return {dish["dish_id"]: dish for dish in dishes}

    def find_seen_dish(self, dish_id: str) -> dict | None:
        """Look in this turn's results, then in the dishes offered earlier in the chat."""
        return self.found.dishes.get(dish_id) or self.list_offered_before().get(dish_id)

    def costs_too_much(self, total: int) -> bool:
        return self.price_limit is not None and total > self.price_limit

    def is_too_expensive(self, dish: dict, portions: int) -> bool:
        if self.dish_limit is not None and dish["price"] > self.dish_limit:
            return True
        return self.costs_too_much(dish["price"] * portions)

    def explain_limit(self, total: int) -> str:
        message = f"That costs Rs {total}, above the user's limit of Rs {self.price_limit}. The "
        message += "cart did not change. Tell them, and offer something that fits. If they raised "
        return message + "or dropped the limit, call save_limits first."

    def find_named_restaurants(self) -> list[str]:
        """From the whole message, because the food part may have lost the name."""
        text = self.chat.messages[-1]["text"] if self.chat.messages else ""
        return [] if WANTS_ELSEWHERE.search(text.lower()) else find_restaurants(text)

    def is_from_elsewhere(self, dish: dict | None) -> bool:
        """True when they named a restaurant and this dish is from another one."""
        named = self.find_named_restaurants()
        return bool(named) and (dish is None or dish["restaurant_name"].lower() not in named)

    def is_too_spicy(self, dish: dict | None) -> bool:
        """Only after 'less spicy'. A dish with an unknown level does not count as milder."""
        if self.spice_limit is None:
            return False
        return dish is None or dish["spice_level"] > self.spice_limit

    def list_milder_mains(self) -> list[dict]:
        """Dishes seen from the restaurant in the cart that can replace the one they have."""
        if self.spice_limit is None or not self.items_before:
            return []
        kinds = {kind_of(item) for item in self.items_before}
        milder = [
            dish
            for dish in self.found.dishes.values()
            if dish["restaurant_name"] == self.cart.get("restaurant_name")
            and not self.is_too_spicy(dish)
            and not is_poor_swap(self.message, dish, self.items_before)
            and kind_of(dish) not in kinds
        ]
        milder = [dish for dish in milder if not self.turns_into_meat(dish)]
        return sorted(milder, key=lambda dish: -dish["rating"])[:3]

    def turns_into_meat(self, dish: dict) -> bool:
        """Mutton in place of paneer is no swap that anyone expects."""
        if self.spice_limit is None or not self.items_before or dish["veg_type"] == "veg":
            return False
        seen = [self.found.dishes.get(item["dish_id"]) for item in self.items_before]
        was_vegetarian = all(before and before["veg_type"] == "veg" for before in seen)
        return was_vegetarian and not list_named(self.message, [dish])

    def point_at_milder(self) -> str:
        fitting = self.list_milder_mains()
        return f" These fit: {cards.list_dishes(fitting)}." if fitting else ""

    def explain_spice(self) -> str:
        if self.spice_limit < 0:
            return "Their dish has spice 0 already, so nothing is milder. Tell them, and stop."
        message = f"They asked for less spice, so only spice {self.spice_limit} or less fits. "
        message += f"Search with max_spice {self.spice_limit}. If nothing fits, say so."
        return message

    def keep_true(self, text: str, dishes: list[dict]) -> str:
        """Only what is right about these dishes. The cart may be named beside them."""
        cart = {"name": "", "restaurant_name": self.cart.get("restaurant_name")}
        text = drop_other_foods(text, [*dishes, *self.items_before, *self.cart["items"], cart])
        return drop_false_mild(text, dishes, self.spice_limit)
