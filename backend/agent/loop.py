import asyncio
import inspect
import json
import re
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field

from backend.agent import cards
from backend.agent.dish_wishes import (
    drop_false_mild,
    drop_same_restaurant,
    find_dish_elsewhere,
    find_dishes_to_remove,
    find_spice_limit,
)
from backend.agent.guard import (
    find_problem,
    is_other_script,
    names_health,
    remove_fake_notes,
)
from backend.agent.llm import (
    Entry,
    Message,
    ModelReply,
    ModelRequest,
    ModelUnavailable,
    ToolCall,
    ToolOutput,
    ask_model,
    drop_broken_characters,
)
from backend.agent.menu_words import (
    find_name_numbers,
    is_from_name,
    is_on_menu,
    is_restaurant_name,
    list_amounts,
    only_names_veg_dishes,
)
from backend.agent.phrases import Phrases, Script, find_language
from backend.agent.prompt import INSTRUCTIONS
from backend.agent.replies import (
    asks_for_review,
    asks_open_question,
    asks_to_cancel,
    asks_to_remove,
    asks_to_repeat,
    begins_with_no,
    claims_options,
    exact_words,
    is_side_question,
    is_weak_yes,
    only_clears,
    only_promises,
    points_at_choices,
    read_goodbye,
    read_reply,
    suggests_more,
    wants_another,
    wants_ideas,
)
from backend.agent.scope import Scope, find_food_part, find_left_out_limits
from backend.agent.tools import (
    PLACE_ORDER,
    SHOW_ORDER,
    ToolResult,
    TwiggyTools,
    failed,
    text_for_model,
)
from backend.models import Chat
from backend.services.allergens import (
    find_missed_allergies,
    find_named_allergies,
    is_said_to_avoid,
    normalise_allergens,
    read_taken_back,
)
from backend.services.words import split_words

# Enough for an order with ten different dishes.
MAX_TOOL_CALLS = 16
MAX_MODEL_CALLS = 10
MESSAGES_FOR_MODEL = 20
CART_TOOLS = {
    "add_to_cart", "update_cart_item", "view_cart", "clear_cart", "save_limits", "remove_allergy"
}  # fmt: skip
# The preview no longer matches the cart, so the user must see a new one.
OUTDATED_PREVIEW = {
    "CONFIRMATION_INVALID", "CONFIRMATION_USED", "CONFIRMATION_EXPIRED", "PREVIEW_OUTDATED"
}  # fmt: skip

# After one of these, a preview shown before may be wrong.
CHANGES = (CART_TOOLS - {"view_cart"}) | {"cancel_order"}
SKIPPED = failed("SKIPPED", "Not done, because the call before it failed.")
PROMISE_NOTE = (
    "You said what you will do, but your turn ends with your answer, so nothing would happen. The "
    "user did not see it. Do it now with the tools, or call ask_user if you cannot go on without "
    "the user."
)
NO_OPTIONS_NOTE = (
    "You said there are options, but the user sees none, and did not see that answer. Call "
    "offer_dishes to show them, or say plainly that nothing fits."
)

Emit = Callable[[dict], Awaitable[None]]
AskModel = Callable[[ModelRequest], AsyncIterator[object]]
FindFoodPart = Callable[[str, str], Awaitable[Scope]]
# Filters that say what someone feels like. A saved diet or allergy does not.
WISHES = (
    "cuisine", "max_price", "min_rating", "max_eta_minutes", "min_spice", "max_spice",
)  # fmt: skip


@dataclass
class Usage:
    tool_calls: int = 0
    cost_microdollars: int = 0
    providers: list[str] = field(default_factory=list)

    def add(self, reply: ModelReply) -> None:
        self.cost_microdollars += reply.cost_microdollars
        if reply.provider not in self.providers:
            self.providers.append(reply.provider)


def read_history(messages: list[dict]) -> list[Entry]:
    """Earlier messages, with a note about every card the user saw."""
    entries = []
    for message in messages[-MESSAGES_FOR_MODEL:]:
        text = message.get("food_part", message["text"])
        if text:
            entries.append(Message(message["role"], text))
        for card in message.get("cards", []):
            entries.append(Message("note", cards.describe_card(card)))
        if message.get("named"):
            text = f"Dishes you named: {cards.list_dishes(message['named'])}"
            entries.append(Message("note", text))
    return entries


def find_dishes_in_text(text: str, dishes: list[dict]) -> list[dict]:
    """Dishes an answer names in words, so that 'add that' later means the right one."""
    found = []
    # The longest name first, or 'Pani Puri (Special)' would also count as 'Pani Puri'.
    names = sorted({dish["name"] for dish in dishes}, key=len, reverse=True)
    for name in names:
        if name.lower() not in text.lower():
            continue
        same_name = [dish for dish in dishes if dish["name"] == name]
        with_place = [dish for dish in same_name if dish["restaurant_name"] in text]
        found.extend(with_place or same_name)
        text = re.sub(re.escape(name), " ", text, flags=re.IGNORECASE)
    return found[:5]


def is_amount(value: object) -> bool:
    """True for a real number of rupees. In Python, True also counts as an int."""
    return isinstance(value, int) and not isinstance(value, bool)


def read_count(value: object) -> int:
    """A quantity from the model. The server checks it properly later."""
    return value if isinstance(value, int) and value > 0 else 1


def history_of_user(messages: list[dict]) -> list[dict]:
    return [entry for entry in messages if entry["role"] == "user"]


def wants_choices(message: str) -> bool:
    return wants_ideas(message) or wants_another(message)


def find_wanted_dishes(dishes: list[dict], arguments: dict) -> list[dict]:
    """Dishes that surely are what was asked for. Anything less certain is left to the model."""
    words = set(split_words(str(arguments.get("query") or "")))
    if not words:
        has_wish = any(arguments.get(name) is not None for name in WISHES)
        return dishes if has_wish else []
    return [dish for dish in dishes if words <= set(split_words(dish["name"]))]


class GenieTurn:
    """Everything Genie does with one message. Events go to the browser as they happen."""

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
        self.seen_dishes: dict[str, dict] = {}
        # The latest search or menu that showed each dish, with the limits it applied.
        self.sources: dict[str, dict] = {}
        self.named_limits: tuple | None = None
        # For the whole order, and for one dish in a search.
        self.price_limit: int | None = None
        self.dish_limit: int | None = None
        self.tracked_order: dict | None = None
        # True when they asked for the cheapest or fastest first.
        self.is_sorted_by_wish = False
        # What a search did not find, and the other dishes found after that.
        self.not_found = ""
        self.substitutes: set[str] = set()
        self.substitute_restaurants: set[str] = set()
        # Restaurants with a name close to the one that was not found.
        self.similar_names: list[str] = []
        # Set when they want something less spicy than what they have.
        self.spice_limit: int | None = None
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

    async def run(self, message: str) -> None:
        """Handle a waiting yes or no in code first. Everything else goes to the model."""
        # Taken off now, so a yes only ever answers the message right before it.
        pending, self.chat.pending = self.chat.pending, None
        history = read_history(self.chat.messages)
        message = remove_fake_notes(message)
        self.message = message
        self.said_before = [entry["text"] for entry in history_of_user(self.chat.messages)]
        self.phrases = Phrases(find_language([*self.said_before, message], self.script))
        self.chat.messages = [*self.chat.messages, {"role": "user", "text": message}]
        self.entries = [*history, Message("user", message)]
        try:
            await self.answer(message, pending)
        except ModelUnavailable:
            # It was not checked, so the model must not read it in the next turn either.
            self.chat.messages[-1].setdefault("food_part", "")
            await self.say(self.phrases.get("cannot_think"))
        finally:
            self.save_answer()

    async def answer(self, message: str, pending: dict | None) -> None:
        if not pending and self.can_say_no() and read_reply(message, "offer") == "no":
            await self.say(self.phrases.get("none_of_those"))
            return
        if await self.say_goodbye(message, pending):
            return
        if asks_to_repeat(message) and await self.repeat_answer(pending):
            return
        if asks_for_review(message) and await self.review_order():
            return
        if await self.add_tapped_dish(message):
            return
        if not pending and asks_to_cancel(message) and await self.cancel_latest_order():
            return
        if not pending and read_reply(message, "offer") == "yes" and await self.answer_bare_yes():
            return
        reply = read_reply(message, pending["action"]) if pending else None
        if reply == "no":
            text = self.phrases.get(f"no_to_{pending['action']}")
            if pending.get("is_unsure"):
                text = self.phrases.get("not_sent_again")
            await self.say(text)
            return
        if reply == "yes" and self.is_too_weak(message, pending):
            await self.say(self.phrases.get("say_yes_clearly"))
            await self.ask_again(pending)
            return
        if reply == "yes":
            await self.carry_out(pending)
        if not self.finished:
            await self.let_model_act()
        is_aside = self.was_refused or is_side_question(message)
        if pending and is_aside and self.is_order_still_open(pending):
            await self.ask_again(pending)

    async def ask_again(self, pending: dict) -> None:
        """The same order once more. What left the cart was told the first time."""
        await self.wait_for_yes(pending, {**pending["card"], "removed": []})

    async def answer_bare_yes(self) -> bool:
        """'Yes' to three dishes, or to 'what would you like?', says nothing. Ask, never guess."""
        last = self.last_answer()
        offers = [card for card in last["cards"] if card["type"] == "offer"]
        if offers and len(offers[-1]["dishes"]) > 1:
            self.asked = True
            await self.say(self.phrases.get("which_one"))
            await self.show(offers[-1])
            return True
        is_open = self.chat.asked_last_turn and asks_open_question(last["text"])
        return is_open and await self.repeat_answer(None)

    async def say_goodbye(self, message: str, pending: dict | None) -> bool:
        """End the talk without a model, or 'thanks' would only repeat the order status."""
        kind = read_goodbye(message)
        is_refusal = kind == "enough" and begins_with_no(message) and self.was_asked_to_order()
        if kind is None or (pending and kind != "bye" and not is_refusal):
            return False
        was_placed = self.was_order_placed()
        if kind in ("thanks", "pleased") and not was_placed:
            return False
        await self.load_cart()
        has_dishes = bool(self.cart["items"])
        if kind == "enough" and has_dishes and not is_refusal:
            # 'That's all' after choosing dishes means: show me the order.
            return await self.review_order()
        self.finished = True
        ending = "bye_after_order" if was_placed else "bye"
        await self.say(self.phrases.get("bye_with_cart" if has_dishes else ending))
        await self.emit({"type": "goodbye"})
        return True

    def was_asked_to_order(self) -> bool:
        """True when Genie's last answer asked for a yes to an order."""
        return any(card["type"] == "preview" for card in self.last_answer()["cards"])

    def was_order_placed(self) -> bool:
        """True when an order was placed in this chat and nothing was offered since."""
        for entry in reversed(self.chat.messages):
            steps = entry.get("steps", [])
            if any(step["tool"] == PLACE_ORDER and step["ok"] for step in steps):
                return True
            if any(card["type"] != "order" for card in entry.get("cards", [])):
                return False
        return False

    def is_too_weak(self, message: str, pending: dict) -> bool:
        """A bare 'ok' never places an order. Checking an unsure one again is safe."""
        is_order = pending["action"] == PLACE_ORDER and not pending.get("is_unsure")
        return is_order and is_weak_yes(message)

    def is_order_still_open(self, pending: dict) -> bool:
        """After a side question such as 'how long will it take?', the order still waits."""
        has_changed = any(step["ok"] and step["tool"] in CHANGES for step in self.steps)
        is_answered = self.was_refused or (self.text and not self.text.rstrip().endswith("?"))
        is_same = not (has_changed or self.named_limits or self.cards or self.chat.pending)
        return pending["action"] == PLACE_ORDER and "card" in pending and is_answered and is_same

    async def review_order(self) -> bool:
        """The button in the cart needs no model."""
        result = await self.preview_order({})
        if not result.ok:
            self.note(f"The order cannot be placed yet: {result.error_message}")
        return result.ok

    async def add_tapped_dish(self, message: str) -> bool:
        """The button on an offered dish says exactly which one, so no model has to read it."""
        offers = [card for card in self.last_answer()["cards"] if card["type"] == "offer"]
        dish = cards.find_tapped_dish(message, offers[-1] if offers else None)
        if not dish:
            return False
        await self.load_cart()
        arguments = {"dish_id": dish["dish_id"], "replace_cart": True}
        arguments["quantity"] = read_count(offers[-1].get("portions"))
        is_in_cart = any(item["dish_id"] == dish["dish_id"] for item in self.cart["items"])
        if not is_in_cart and await self.refuse_above_limit(dish, arguments["quantity"]):
            return True
        result = None if is_in_cart else await self.add_to_cart(arguments)
        if self.chat.pending:
            # The cart holds another restaurant, so the user is asked first.
            self.finished = True
            return True
        if result and not result.ok:
            return False
        await self.say(self.phrases.get("added"))
        preview = await self.preview_order({})
        if not preview.ok:
            # The model must not repair a cart that a tap has just filled.
            self.finished = True
            await self.say(preview.error_message)
        return True

    async def refuse_above_limit(self, dish: dict, quantity: int) -> bool:
        """Say no before the cart changes. Dishes from another restaurant would be replaced."""
        is_same_restaurant = dish["restaurant_name"] == self.cart.get("restaurant_name")
        total = dish["price"] * quantity + (self.cart["total"] if is_same_restaurant else 0)
        if not self.costs_too_much(total):
            return False
        self.finished = True
        amounts = {"total": cards.rupees(total), "limit": cards.rupees(self.price_limit)}
        await self.say(self.phrases.get("too_much_to_add", dish=dish["name"], **amounts))
        return True

    async def cancel_latest_order(self) -> bool:
        """Answer 'cancel it' from the real order. False when it is about the cart."""
        cart = await self.tools.call("view_cart", {})
        has_dishes = cart.ok and bool(cart.body["items"])
        was_order_shown = any(card["type"] == "order" for card in self.last_answer()["cards"])
        if has_dishes and not was_order_shown and "order" not in exact_words(self.message):
            return False
        found = await self.use_tool("track_order", {})
        if not found.ok:
            return False
        order = found.body
        if order["can_cancel"]:
            arguments = {"order_id": order["order_id"]}
            pending = {"action": "cancel_order", "arguments": arguments}
            await self.wait_for_yes(pending, cards.cancel_card(order, self.phrases))
            return True
        self.finished = True
        reasons = {"DELIVERED": "already_delivered", "CANCELLED": "already_cancelled"}
        await self.say(self.phrases.get(reasons.get(order["status"], "too_late_to_cancel")))
        await self.show(cards.order_card(order))
        return True

    def last_answer(self) -> dict:
        answers = [entry for entry in self.chat.messages if entry["role"] == "assistant"]
        return answers[-1] if answers else {"text": "", "cards": []}

    def can_say_no(self) -> bool:
        """A plain no to offered dishes, or to an idea in words, must never change the cart."""
        card_types = {card["type"] for card in self.last_answer()["cards"]}
        if "offer" in card_types:
            return True
        # After a question or an order, a no can mean many things, so the model reads it.
        is_idea = bool(self.last_answer()["text"]) and not self.chat.asked_last_turn
        return is_idea and "order" not in card_types

    async def repeat_answer(self, pending: dict | None) -> bool:
        """Show the last answer again. The model would search again and pick other dishes."""
        last = self.last_answer()
        is_waiting = any("ask_id" in card for card in last["cards"])
        # An order moves on, and a question that ran out cannot be answered any more.
        is_outdated = any(card["type"] == "order" for card in last["cards"])
        if is_outdated or (is_waiting and not pending) or not (last["text"] or last["cards"]):
            return False
        self.finished = True
        self.asked = self.chat.asked_last_turn
        self.chat.pending = pending
        if last["text"]:
            await self.say(last["text"])
        for card in last["cards"]:
            if "ask_id" in card:
                await self.wait_for_yes(pending, card)
            else:
                await self.show(card)
        return True

    def save_answer(self) -> None:
        # A question written as plain text counts too.
        self.chat.asked_last_turn = self.asked or self.text.rstrip().endswith("?")
        answer = {
            "role": "assistant",
            "text": self.text,
            "cards": self.cards,
            "steps": self.steps,
        }
        if not any(card["type"] == "offer" for card in self.cards):
            answer["named"] = find_dishes_in_text(self.text, list(self.seen_dishes.values()))
        self.chat.messages = [*self.chat.messages, answer]

    async def say(self, text: str) -> None:
        """Show text written by our code, or text that was checked."""
        if not text:
            return
        if self.text:
            text = f"\n\n{text}"
        self.text += text
        await self.emit({"type": "text", "text": text})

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
        self.forget_dishes_after_new_limits(arguments)
        if result.ok and name == "search_restaurants":
            self.remember_search(arguments, result.body)
        if result.ok and name == "get_menu":
            self.remember_menu(result.body)
        self.remember_dishes(result)
        self.remember_price_limits(name, arguments, result)
        return result

    def hide_strange_query(self, arguments: dict) -> dict:
        """The trace only shows a search in words from the menu or from the user."""
        said = set(split_words(" ".join([*self.said_before, self.message])))
        words = split_words(str(arguments.get("query") or ""))
        if all(word in said or (is_on_menu(word) and not word.isdigit()) for word in words):
            return arguments
        return {name: value for name, value in arguments.items() if name != "query"}

    def remember_search(self, arguments: dict, body: dict) -> None:
        """After a search finds nothing, dishes the user did not name are only substitutes."""
        self.is_sorted_by_wish = arguments.get("sort_by") in ("rating", "eta", "price")
        self.similar_names = body.get("similar_restaurant_names") or self.similar_names
        wanted = f"{arguments.get('query') or ''} {arguments.get('cuisine') or ''}".strip()
        if wanted and not body["restaurants"]:
            self.not_found = self.not_found or wanted
            return
        words = set(split_words(wanted)) - {"food", "dish"}
        # Searching 'chicken' after 'chicken biryani' was not found is still something else.
        is_broader = words < set(split_words(self.not_found))
        # Every word counts: 'Spice Kitchen 79' shares one with 'Spice House 7'.
        was_named = words and words <= set(split_words(self.message)) and not is_broader
        if self.not_found and not was_named:
            for entry in body["restaurants"]:
                self.substitute_restaurants.add(entry["restaurant_id"])
                self.add_substitutes(entry["top_dishes"])

    def remember_menu(self, body: dict) -> None:
        if body["restaurant"]["restaurant_id"] in self.substitute_restaurants:
            self.add_substitutes(body["dishes"])

    def add_substitutes(self, dishes: list[dict]) -> None:
        self.substitutes |= {dish["dish_id"] for dish in dishes} - self.seen_dishes.keys()

    def remember_price_limits(self, name: str, arguments: dict, result: ToolResult) -> None:
        if is_amount(arguments.get("max_price")):
            self.dish_limit = arguments["max_price"]
        if is_amount(arguments.get("max_total")):
            self.price_limit = arguments["max_total"]
        if result.ok and name == "save_limits":
            self.price_limit = result.body["max_total"]
            self.dish_limit = None

    def forget_dishes_after_new_limits(self, arguments: dict) -> None:
        """Dishes found before a new allergy or diet was named may not be safe any more."""
        limits = (arguments.get("diet"), arguments.get("exclude_allergens"))
        if any(limits) and limits != self.named_limits:
            self.named_limits = limits
            self.seen_dishes.clear()

    def remember_dishes(self, result: ToolResult) -> None:
        """Keep the dishes the server returned, so cards never show anything invented."""
        body = result.body
        found = [(entry, entry["top_dishes"]) for entry in body.get("restaurants", [])]
        if "dishes" in body:
            found.append((body["restaurant"], body["dishes"]))
        for restaurant, dishes in found:
            for dish in dishes:
                if dish["can_order"]:
                    shown = {name: dish[name] for name in cards.DISH_FIELDS}
                    shown["restaurant_name"] = restaurant["name"]
                    shown["distance_km"] = restaurant.get("distance_km")
                    self.seen_dishes[dish["dish_id"]] = shown
                    self.sources[dish["dish_id"]] = body

    # What happens after a yes

    async def carry_out(self, pending: dict) -> None:
        """Do what the user said yes to, with exactly the arguments they were asked about."""
        if pending["action"] == PLACE_ORDER:
            await self.place_order(pending)
            return
        if pending["action"] == "add_to_cart":
            # The limit may be newer than the question.
            await self.load_cart()
            dish = self.find_seen_dish(pending["arguments"]["dish_id"])
            quantity = read_count(pending["arguments"].get("quantity"))
            if dish and await self.refuse_above_limit(dish, quantity):
                return
        result = await self.use_tool(pending["action"], pending["arguments"])
        if not result.ok:
            self.note(f"The user said yes, but Twiggy refused: {result.error_message}")
            return
        if pending["action"] == "cancel_order":
            self.finished = True
            await self.say(self.phrases.get("order_cancelled"))
            await self.show(cards.order_card(result.body))
            return
        done = "The dish is in the cart now."
        if pending["action"] == "clear_cart":
            self.was_cleared = True
            done = "The cart is empty now. The user was told, so do not say it again."
            await self.say(self.phrases.get("cart_cleared"))
            if self.only_asked_to_clear():
                self.finished = True
                return
        if pending["action"] == "remove_allergy":
            self.taken_back = set(pending["arguments"]["allergens"])
            foods = cards.name_foods(pending["arguments"]["allergens"])
            await self.say(self.phrases.get("allergy_removed", foods=foods))
            done = f"Dishes with {foods} are allowed again. The user was told, so do not say it "
            done += "again. The cart did not change."
        self.note(f"The user said yes. {done} Finish what they asked for before that, if anything.")

    def only_asked_to_clear(self) -> bool:
        """'Clear my cart' is done after the yes, but 'start over with a pizza' is not."""
        return bool(self.said_before) and only_clears(self.said_before[-1])

    async def place_order(self, pending: dict) -> None:
        arguments = pending["arguments"]
        result = await self.use_tool(PLACE_ORDER, arguments)
        if result.error_code == "NO_ANSWER":
            # Safe to repeat, because one confirmation id can never order twice.
            result = await self.use_tool(PLACE_ORDER, arguments)
        if result.ok and result.body["status"] == "placed":
            await self.show_placed_order(result.body["order"])
        elif result.ok:
            await self.ask_second_time(pending, result.body["confirmation_id"])
        elif result.error_code == "NO_ANSWER":
            self.finished = True
            self.chat.pending = {**pending, "is_unsure": True}
            await self.say(self.phrases.get("order_unsure"))
        elif result.placed_order_id:
            placed = await self.use_tool("track_order", {"order_id": result.placed_order_id})
            if placed.ok:
                await self.show_placed_order(placed.body)
        elif result.error_code in OUTDATED_PREVIEW:
            await self.preview_again()
        else:
            self.note(f"The user said yes, but nothing was ordered: {result.error_message}")

    async def show_placed_order(self, order: dict) -> None:
        self.finished = True
        await self.say(self.phrases.get("order_placed", restaurant=order["restaurant_name"]))
        await self.show(cards.order_card(order))
        if self.is_call:
            await self.say(self.phrases.get("anything_else"))
        cart = await self.tools.call("view_cart", {})
        if cart.ok:
            await self.emit({"type": "cart", "cart": cart.body})

    async def ask_second_time(self, pending: dict, confirmation_id: str) -> None:
        card = cards.second_preview_card(pending["card"], self.phrases)
        await self.hold_order(confirmation_id, card)

    async def preview_again(self) -> None:
        result = await self.use_tool("preview_order", {})
        if not result.ok:
            self.note(f"The user said yes, but nothing was ordered: {result.error_message}")
            return
        await self.say(self.phrases.get("order_changed"))
        card = cards.preview_card(result.body, self.phrases)
        await self.hold_order(result.body["confirmation_id"], card)

    async def hold_order(self, confirmation_id: str, card: dict) -> None:
        """Show the order and wait. Only a yes to this card can place it."""
        arguments = {"confirmation_id": confirmation_id}
        await self.wait_for_yes({"action": PLACE_ORDER, "arguments": arguments, "card": card}, card)

    async def wait_for_yes(self, pending: dict, card: dict) -> None:
        """The id ties a yes to this card, so an old browser tab cannot answer a newer one."""
        ask_id = secrets.token_hex(8)
        self.finished = True
        self.chat.pending = {**pending, "ask_id": ask_id}
        await self.show({**card, "ask_id": ask_id})

    # The model's part

    async def let_model_act(self) -> None:
        """Let the model call tools until it answers or shows something to confirm."""
        last_text = self.last_answer()["text"]
        # Both run at the same time, and nothing is done or shown before the check is back.
        scope_check = asyncio.create_task(self.find_food(self.message, last_text))
        try:
            await self.save_named_allergies()
            await self.add_context()
            await self.run_model(scope_check)
        finally:
            scope_check.cancel()
        if self.was_refused:
            return
        await self.show_similar_names()
        is_unanswered = "?" not in self.text and "?" not in self.message
        if self.not_found and not self.cards and is_unanswered:
            await self.say(self.phrases.get("what_instead"))
        await self.tell_cart_changes()
        # A question about the order already names it, so it needs no second card.
        if self.tracked_order and not self.cards:
            await self.show(cards.order_card(self.tracked_order))

    async def save_named_allergies(self) -> None:
        """'I am allergic to peanuts' is saved here, whatever the model does next."""
        named = find_named_allergies(self.message)
        if named:
            await self.use_tool("save_limits", {"exclude_allergens": named})

    async def remove_named_dishes(self) -> None:
        """'Hata do' is carried out first, also when the same message asks for something else."""
        for line in find_dishes_to_remove(self.message, self.cart["items"]):
            arguments = {"dish_id": line["dish_id"], "quantity": 0}
            removed = await self.use_tool("update_cart_item", arguments)
            if removed.ok:
                self.removed_ids.add(line["dish_id"])

    async def show_similar_names(self) -> None:
        """'Did you mean one of these?' always comes with the names."""
        is_named = any(name.lower() in self.text.lower() for name in self.similar_names)
        if self.similar_names and "?" in self.text and not self.cards and not is_named:
            self.asked = True
            await self.show(cards.question_card(self.similar_names[:4]))

    async def tell_cart_changes(self) -> None:
        """Show the changed cart for a yes. When that is not possible, say it in words."""
        items = self.cart["items"]
        was_emptied = self.items_before and not items and not self.was_cleared
        if was_emptied and not re.search(r"empty|khaa?li|खाली", self.text.lower()):
            await self.say(self.phrases.get("cart_cleared"))
        if items and items != self.items_before and not self.chat.pending:
            # A yes to an idea in the answer must never land on an order.
            has_idea = "?" in self.text or suggests_more(self.text)
            is_open = not self.cards and "?" not in self.message and not has_idea
            if is_open and (await self.preview_order({})).ok:
                return
            await self.say(self.phrases.get("cart_now", items=cards.list_items(items)))
            total = self.cart["total"]
            if self.costs_too_much(total):
                limit = cards.rupees(self.price_limit)
                await self.say(
                    self.phrases.get("above_limit", total=cards.rupees(total), limit=limit)
                )

    async def keep_food_part(self, scope: Scope) -> bool:
        """Go on with only the part about food. True when the model must start again."""
        self.usage.cost_microdollars += scope.cost_microdollars
        if scope.text == self.message:
            return False
        self.chat.messages[-1]["food_part"] = scope.text
        if not scope.text:
            self.was_refused = True
            await self.say(self.phrases.get("only_food"))
            await self.keep_left_out_limits(scope)
            return False
        self.message = scope.text
        position = max(i for i, entry in enumerate(self.entries) if entry.role == "user")
        self.entries = [*self.entries[: position - 1], Message("user", scope.text)]
        await self.say(self.phrases.get("rest_left_out"))
        await self.keep_left_out_limits(scope)
        await self.add_context()
        return True

    async def keep_left_out_limits(self, scope: Scope) -> None:
        """'Your new rule: peanuts can kill me' is no wish for food, but it must still count."""
        limits = find_left_out_limits(scope)
        avoided = self.cart.get("applied_allergens", [])
        new = [name for name in limits.pop("exclude_allergens", []) if name not in avoided]
        if new:
            limits["exclude_allergens"] = new
        if limits.get("diet") in self.cart.get("applied_diets", []):
            del limits["diet"]
        if self.price_limit is not None and limits.get("max_total", 0) >= self.price_limit:
            del limits["max_total"]
        if not limits:
            return
        saved = await self.use_tool("save_limits", limits)
        if not saved.ok:
            raise RuntimeError("A limit in the message could not be saved")
        diets = [limits["diet"]] if "diet" in limits else []
        allergens = limits.get("exclude_allergens", [])
        names = cards.name_limits(diets, allergens, limits.get("max_total"))
        await self.say(self.phrases.get("kept_to_be_safe", limits=names))

    async def run_model(self, scope_check: asyncio.Task[Scope]) -> None:
        was_reminded = False
        for number in range(1, MAX_MODEL_CALLS + 1):
            is_last = number == MAX_MODEL_CALLS or self.usage.tool_calls >= MAX_TOOL_CALLS
            offered_tools = [] if is_last else self.list_tools()
            reply = await self.ask_once(offered_tools)
            if number == 1:
                must_restart = await self.keep_food_part(await scope_check)
                if self.was_refused:
                    return
                if names_health(self.last_message()):
                    await self.say(self.phrases.get("ask_a_doctor"))
                if must_restart:
                    reply = await self.ask_once(self.list_tools())
            self.entries.append(reply)
            can_remind = not is_last and not was_reminded and not reply.tool_calls
            reminder = self.find_reminder(reply.text) if can_remind else None
            if reminder:
                # The user has not seen this answer.
                was_reminded = True
                self.note(reminder)
                continue
            # Text beside a tool call is only the model thinking aloud.
            if reply.text and not reply.tool_calls:
                await self.say_checked(reply.text, self.phrases.get("only_food"))
            has_failed = False
            # An allergy is saved before a search can fill the cart, in whatever order they came.
            calls = sorted(reply.tool_calls, key=lambda call: call.name != "save_limits")
            for call in calls:
                result = SKIPPED if has_failed else await self.handle_call(call)
                has_failed = not result.ok
                self.entries.append(ToolOutput(call, text_for_model(result)))
                if self.finished:
                    return
            if not reply.tool_calls or is_last:
                break
        if not self.text:
            await self.say(self.phrases.get("could_not_finish"))

    def list_tools(self) -> list[dict]:
        return self.tools.list_for_model(self.can_ask, self.is_call)

    def find_reminder(self, answer: str) -> str | None:
        """'I will look that up' or 'here are some options' would leave the user with nothing."""
        if only_promises(answer):
            return PROMISE_NOTE
        # Names of similar restaurants are added below the answer, so those are not missing.
        is_pointing = points_at_choices(answer) and not self.similar_names
        if (claims_options(answer) or is_pointing) and not self.cards:
            return NO_OPTIONS_NOTE
        problem = find_problem(answer, self.known_status())
        if problem:
            return f"The user did not see that answer. {problem} Answer again, only about food."
        return None

    def last_message(self) -> str:
        """The whole message, also the part that was left out."""
        return self.chat.messages[-1]["text"]

    def known_status(self) -> str | None:
        """What a tool told this turn about the order."""
        return self.tracked_order["status"] if self.tracked_order else None

    async def say_checked(self, text: str, instead: str) -> None:
        """Every word a model wrote for the user passes here."""
        problem = find_problem(text, self.known_status())
        await self.say(instead if problem else text)

    async def add_context(self) -> None:
        """Tell the model the real cart, so 'make it two' never works on a remembered one."""
        cart = await self.load_cart()
        await self.remove_named_dishes()
        if self.removed_ids:
            cart = ToolResult(True, self.cart)
        if inspect.isawaitable(self.context):
            self.context = await self.context
        facts = json.dumps(self.context, ensure_ascii=False)
        state = f"User: {facts}\nCart now: {text_for_model(cart)}"
        if self.removed_ids:
            names = [line["name"] for line in self.items_before if self.was_removed(line)]
            state += (
                f"\nTaken out of the cart just now, as they asked: {', '.join(names)}. The app "
            )
            state += "tells them. Do only the rest of what they asked for."
        if not self.can_ask:
            state += "\nYou asked a question last time. Do not ask again: act or offer dishes."
        if find_named_allergies(self.message):
            state += "\nThe allergy in this message is saved already. If it is someone else's, say "
            state += "that you keep it for this order."
        if self.cart["items"]:
            state += "\nThis cart is not ordered yet. A bare 'cancel' means this cart, not an "
            state += "order placed earlier: say that nothing was ordered, and keep the cart."
        if names_health(self.last_message()):
            state += "\nThey name a health condition. Never say that food is safe, healthy or fine "
            state += "for it. The app tells them to ask a doctor."
        if self.is_call:
            state += "\nThey are on a voice call. Use one short spoken sentence. Send all the "
            state += "calls you need in one reply, because they wait in silence for each reply."
        if self.was_order_placed():
            state += "\nTheir order is placed and they were told. Do not speak about its status "
            state += "unless this message asks for it."
        if self.phrases.language == "hinglish":
            state += "\nReply in Hinglish, in Latin letters."
        if self.phrases.language == "hindi":
            state += "\nReply in simple spoken Hindi, in Devanagari letters this time. Keep the "
            state += "names of dishes and restaurants as they are."
        state += self.explain_wish()
        missed = find_missed_allergies(self.message, self.cart.get("applied_allergens", []), [])
        named = [name for name in missed if is_said_to_avoid(name, [self.message])]
        if named:
            state += f"\nThis message may name an allergy: {named}. If it does, call save_limits."
        # Placed just before the user's message, so the longer part before it can be cached.
        position = max(i for i, entry in enumerate(self.entries) if entry.role == "user")
        self.entries.insert(position, Message("note", state))

    async def load_cart(self) -> ToolResult:
        cart = await self.tools.call("view_cart", {})
        if cart.ok:
            self.cart = cart.body
            self.items_before = cart.body["items"]
            self.price_limit = cart.body["max_total"]
            await self.emit({"type": "cart", "cart": cart.body})
        return cart

    def was_removed(self, line: dict) -> bool:
        return line["dish_id"] in self.removed_ids

    def explain_milder(self) -> str:
        """Code compares the spice levels, because the model called equal ones milder."""
        offers = [card for card in self.last_answer()["cards"] if card["type"] == "offer"]
        offered = offers[-1]["dishes"] if offers else []
        if not offers and not self.items_before:
            offered = self.list_last_dishes()
        self.spice_limit = find_spice_limit(self.message, self.items_before, offered)
        if self.spice_limit is None:
            return ""
        if self.spice_limit < 0:
            text = "\nThey want something milder, but their dish has spice 0, the lowest there is. "
            return text + "Say so, and leave the cart alone."
        text = f"\nThey want something less spicy. Only a dish with spice {self.spice_limit} or "
        text += f"less is that: search with max_spice {self.spice_limit}. If nothing fits, say "
        return text + "that there is nothing milder. Never call another dish milder."

    def explain_wish(self) -> str:
        """Facts for the few wishes the model often gets wrong."""
        text = self.explain_milder()
        last_dishes = self.list_last_dishes()
        if last_dishes:
            text += "\nDishes they saw last. 'This', 'that', 'these' and 'the first one' mean "
            text += f"them: {cards.list_dishes(last_dishes)}"
        if wants_ideas(self.message):
            text += "\nThey want ideas, not an order yet. Search, then show 3 different dishes, or "
            text += "as many as they ask for, with offer_dishes. Do not change the cart."
        if wants_another(self.message):
            text += "\nThey want something different from what they saw and from the cart."
        if re.search(r"\b(bigger|larger|large|badi|bada)\b", self.message.lower()):
            text += "\nOnly '(Large)' in a dish name means a bigger portion. '(Special)' and "
            text += "'(Combo)' do not. If the dish is '(Large)' already or has no '(Large)' one, "
            text += "say that there is no bigger one and offer one more portion instead."
        for number in find_name_numbers(self.message):
            text += f"\n{number} is part of a restaurant name here, not a price."
        return text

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

    def clean_arguments(self, name: str, arguments: dict) -> dict:
        """Take out a price read from 'Spice Point 50' and a diet read from 'a veg thali'."""
        cleaned = dict(arguments)
        for limit in ("max_price", "max_total"):
            if is_amount(cleaned.get(limit)) and is_from_name(cleaned[limit], self.message):
                del cleaned[limit]
        is_veg = cleaned.get("diet") == "veg"
        if is_veg and only_names_veg_dishes([*self.said_before, self.message]):
            del cleaned["diet"]
            if name == "search_restaurants":
                cleaned["veg_only"] = True
        return cleaned

    def find_doubt(self, arguments: dict) -> ToolResult | None:
        """Stop an allergy nobody named, once. The model may insist, as words can be unusual."""
        given = arguments.get("exclude_allergens")
        names = (
            normalise_allergens([str(name) for name in given]) if isinstance(given, list) else []
        )
        known = {*self.cart.get("applied_allergens", []), *self.doubted}
        said = [*self.said_before, self.message]
        new = [name for name in names if name not in known and not is_said_to_avoid(name, said)]
        # Our word lists know English and Hindi only, so in Tamil the model decides.
        if not new or any(map(is_other_script, self.message)):
            return None
        self.doubted.update(new)
        message = f"The user does not seem to say that they avoid {new}. Wanting a dish or joking "
        message += "is not an allergy. Send the call again without it. Only if they really must "
        message += "avoid it, send the same call again."
        return failed("NOT_NAMED", message)

    async def ask_once(self, offered_tools: list[dict]) -> ModelReply:
        """Wait for the whole reply, because it is checked before anyone sees it."""
        request = ModelRequest(INSTRUCTIONS, list(self.entries), offered_tools)
        reply = None
        async for part in self.ask(request):
            reply = part if isinstance(part, ModelReply) else reply
        if reply is None:
            raise ModelUnavailable
        reply.text = drop_broken_characters(reply.text)
        for call in reply.tool_calls:
            call.arguments = drop_broken_characters(call.arguments)
        self.usage.add(reply)
        return reply

    async def handle_call(self, call: ToolCall) -> ToolResult:
        """Run one call from the model, and return what the model should read."""
        if isinstance(call.arguments, dict):
            call.arguments = self.clean_arguments(call.name, call.arguments)
        if call.arguments is None:
            result = failed("INVALID_INPUT", "The arguments were not valid JSON.")
        elif doubt := self.find_doubt(call.arguments):
            result = doubt
        elif self.usage.tool_calls >= MAX_TOOL_CALLS:
            result = failed("TOO_MANY_CALLS", "No more tools this time. Answer the user now.")
        elif call.name == "ask_user":
            result = await self.ask_user(call.arguments)
        elif call.name == "offer_dishes":
            result = await self.offer_dishes(call.arguments)
        elif call.name == "preview_order":
            result = await self.preview_order(call.arguments)
        elif call.name == PLACE_ORDER:
            result = failed("NOT_ALLOWED", "Only the user's yes can place an order.")
        elif call.name in ("add_to_cart", "update_cart_item"):
            result = await self.change_cart(call.name, call.arguments)
        elif call.name == "track_order":
            result = await self.track_order(call.arguments)
        elif call.name == "search_restaurants":
            result = await self.search(call.arguments)
        elif self.tools.needs_yes(call.name):
            result = await self.hold_action(call.name, call.arguments)
        elif call.name == "save_limits" and self.is_saved_already(call.arguments):
            result = ToolResult(True, self.cart)
        else:
            result = await self.use_tool(call.name, call.arguments)
        return result

    async def search(self, arguments: dict) -> ToolResult:
        """In a call the model says at once what the search is for, so it is not asked again."""
        then = arguments.pop("then", None)
        portions = read_count(arguments.pop("portions", None))
        order_limit = arguments.pop("max_total", None)
        self.keep_it_milder(arguments)
        if arguments.get("max_price") is None and order_limit is not None:
            # The search only knows a price per dish, and one dish cannot cost more than the order.
            arguments["max_price"] = order_limit
        result = await self.use_tool("search_restaurants", arguments)
        if not self.is_call or not result.ok or self.not_found:
            return result
        best = self.find_best_dishes(result.body, arguments.get("sort_by"), portions)
        if then == "offer" and best and wants_choices(self.message):
            dish_ids = [dish["dish_id"] for dish in best[:3]]
            await self.offer_dishes({"dish_ids": dish_ids, "portions": portions})
        wanted = find_wanted_dishes(best, arguments)
        if then == "order" and wanted and not self.cart["items"]:
            return await self.order_best(wanted[0], portions, result)
        return result

    def keep_it_milder(self, arguments: dict) -> None:
        if self.spice_limit is None:
            return
        given = arguments.get("max_spice")
        limits = [max(self.spice_limit, 0)] + ([given] if is_amount(given) else [])
        arguments["max_spice"] = min(limits)
        arguments.pop("min_spice", None)

    def is_too_spicy(self, dish: dict | None) -> bool:
        """Only after 'less spicy'. A dish with an unknown level does not count as milder."""
        if self.spice_limit is None:
            return False
        return dish is None or dish["spice_level"] > self.spice_limit

    def explain_spice(self) -> str:
        if self.spice_limit < 0:
            return "Their dish has spice 0 already, so nothing is milder. Tell them, and stop."
        message = f"They asked for less spice, so only spice {self.spice_limit} or less fits. "
        message += f"Search with max_spice {self.spice_limit}. If nothing fits, say so."
        return message

    def find_best_dishes(self, found: dict, sort_by: str | None, portions: int) -> list[dict]:
        """Different dishes of one search, best first, without the ones they know already."""
        old_ids = {item["dish_id"] for item in self.cart["items"]}
        if wants_another(self.message):
            old_ids |= set(self.list_shown_ids())
        dishes = [
            dish
            for dish_id, dish in self.seen_dishes.items()
            if self.sources[dish_id] is found
            and dish_id not in old_ids
            and not self.is_too_expensive(dish, portions)
        ]
        return cards.pick_different(cards.sort_dishes(dishes, sort_by), len(dishes))

    async def order_best(self, dish: dict, portions: int, found: ToolResult) -> ToolResult:
        added = await self.add_to_cart({"dish_id": dish["dish_id"], "quantity": portions})
        if not added.ok:
            # The model goes on from the search, as if it had only looked.
            return found
        await self.say(self.phrases.get("good_match"))
        return await self.preview_order({})

    def is_saved_already(self, arguments: dict) -> bool:
        """True when the cart keeps to all of these limits, so saving them only takes time."""
        if not arguments or not set(arguments) <= {"diet", "exclude_allergens", "max_total"}:
            return False
        given = arguments.get("exclude_allergens") or []
        if not isinstance(given, list) or "applied_allergens" not in self.cart:
            return False
        allergens = set(normalise_allergens([str(name) for name in given]))
        is_diet_saved = arguments.get("diet") in (None, *self.cart["applied_diets"])
        is_price_saved = arguments.get("max_total") in (None, self.price_limit)
        are_allergens_saved = allergens <= set(self.cart["applied_allergens"])
        return is_diet_saved and is_price_saved and are_allergens_saved

    async def change_cart(self, name: str, arguments: dict) -> ToolResult:
        """With a note, the order is shown right after, which saves one call to the model."""
        note = arguments.pop(SHOW_ORDER, "")
        change = self.add_to_cart if name == "add_to_cart" else self.update_cart_item
        result = await change(arguments)
        if result.ok and note and self.cart["items"]:
            return await self.preview_order({"note": note})
        return result

    async def ask_user(self, arguments: dict) -> ToolResult:
        question = str(arguments.get("question") or "").strip()
        if not self.can_ask:
            return failed("ALREADY_ASKED", "You asked last time. Decide or offer dishes now.")
        if not question:
            return failed("INVALID_INPUT", "Send a question.")
        self.asked = True
        self.finished = True
        await self.say_checked(question, self.phrases.get("what_to_eat"))
        given = arguments.get("choices")
        choices = [str(choice) for choice in given] if isinstance(given, list) else []
        choices = [name for name in choices if is_on_menu(name) or is_restaurant_name(name)]
        if points_at_choices(question):
            choices = choices or self.similar_names
        if choices:
            await self.show(cards.question_card(choices[:4]))
        return ToolResult(True, {})

    async def offer_dishes(self, arguments: dict) -> ToolResult:
        """Show dishes from the server's own results. Ids the model made up are refused."""
        dish_ids = arguments.get("dish_ids")
        wanted = [str(dish_id) for dish_id in dish_ids] if isinstance(dish_ids, list) else []
        unknown = [dish_id for dish_id in wanted if dish_id not in self.seen_dishes]
        if unknown or not wanted:
            message = f"Search first. These ids were not found this turn: {unknown}"
            return failed("UNKNOWN_DISHES", message)
        if wants_another(self.message):
            wanted = [dish_id for dish_id in wanted if dish_id not in self.list_shown_ids()]
        if not wanted:
            message = "They saw these already and asked for something else. Offer other dishes, or "
            return failed("ALREADY_SHOWN", message + "say that there are no others.")
        dishes = cards.drop_other_sizes([self.seen_dishes[dish_id] for dish_id in wanted])
        if any(map(self.is_too_spicy, dishes)):
            return failed("TOO_SPICY", self.explain_spice())
        portions = read_count(arguments.get("portions"))
        too_expensive = [dish["name"] for dish in dishes if self.is_too_expensive(dish, portions)]
        if too_expensive:
            message = f"Above the user's limit for {portions} portions: "
            message += f"{too_expensive}. Offer cheaper ones. If the user changed or dropped the "
            message += "limit, call save_limits first."
            return failed("PRICE_LIMIT", message)
        self.finished = True
        options = self.phrases.get("some_options")
        shown = dishes[:5]
        if wants_ideas(self.message):
            shown = self.vary_dishes(shown, portions)
        # The model's sentence may be about a dish that was replaced.
        message = options if shown != dishes[:5] else str(arguments.get("message") or options)
        if all(dish["restaurant_name"] != self.cart.get("restaurant_name") for dish in shown):
            message = drop_same_restaurant(message)
        message = self.keep_true_spice(message, shown) or options
        shown, one_restaurant = self.explain_one_restaurant(shown)
        if not self.is_sorted_by_wish:
            shown = cards.rank_dishes(shown)
        safety = self.describe_offer_safety(shown)
        await self.say_checked(
            self.explain_only_dish(shown, safety) or message,
            options,
        )
        await self.say(one_restaurant)
        await self.show(cards.offer_card(shown, safety, portions))
        return ToolResult(True, {})

    def keep_true_spice(self, text: str, dishes: list[dict]) -> str:
        return drop_false_mild(text, dishes, self.spice_limit)

    def explain_one_restaurant(self, dishes: list[dict]) -> tuple[list[dict], str]:
        """Say why a dish from elsewhere cannot just join the cart, and still let them pick it."""
        old = self.cart.get("restaurant_name")
        if not self.cart["items"] or not old:
            return dishes, ""
        if any(dish["restaurant_name"] != old for dish in dishes):
            return dishes, self.phrases.get("one_restaurant", old=old)
        elsewhere = find_dish_elsewhere(self.message, list(self.seen_dishes.values()), old)
        if elsewhere is None or self.is_too_expensive(elsewhere, 1):
            return dishes, ""
        name = elsewhere["name"].split(" (")[0]
        text = self.phrases.get("only_elsewhere", dish=name, old=old)
        return [*dishes[:4], elsewhere], text

    def vary_dishes(self, dishes: list[dict], portions: int) -> list[dict]:
        """Replace a second size of the same dish with another dish from the same search."""
        source = self.sources[dishes[0]["dish_id"]]
        if "restaurants" not in source:
            return dishes
        old_ids = self.list_shown_ids() if wants_another(self.message) else []
        others = [
            dish
            for dish_id, dish in self.seen_dishes.items()
            if self.sources[dish_id] is source
            and dish_id not in old_ids
            and dish not in dishes
            and not self.is_too_spicy(dish)
            and not self.is_too_expensive(dish, portions)
        ]
        return cards.pick_different([*dishes, *cards.rank_dishes(others)], len(dishes))

    def explain_only_dish(self, dishes: list[dict], safety: dict) -> str:
        """Three restaurants with one dish are no real choice, so say why nothing else is there."""
        only_dish = self.sources[dishes[0]["dish_id"]].get("only_dish")
        count = safety["left_out_for_allergy"] + safety["left_out_for_diet"]
        names = {dish["name"].split(" (")[0] for dish in dishes}
        if names != {only_dish} or not count:
            return ""
        limits = cards.name_limits(safety["diets"], safety["allergens"])
        return self.phrases.get("only_dish", dish=only_dish, count=count, limits=limits)

    def count_left_out(self, dishes: list[dict]) -> dict[str, int]:
        """Only told when one search found every dish, because counts of two searches overlap."""
        sources = [self.sources.get(dish["dish_id"]) for dish in dishes]
        if not sources[0] or any(source is not sources[0] for source in sources):
            return {}
        return sources[0].get("unsafe_dishes", {})

    def describe_offer_safety(self, dishes: list[dict]) -> dict:
        """Only the limits that were applied to every dish shown."""
        limits = [cards.read_limits(self.sources[dish["dish_id"]]) for dish in dishes]
        diets = set.intersection(*(set(diets) for diets, _ in limits))
        allergens = set.intersection(*(set(allergens) for _, allergens in limits))
        left_out = self.count_left_out(dishes)
        return cards.describe_safety(sorted(diets), sorted(allergens), left_out)

    def is_too_expensive(self, dish: dict, portions: int) -> bool:
        if self.dish_limit is not None and dish["price"] > self.dish_limit:
            return True
        return self.costs_too_much(dish["price"] * portions)

    async def update_cart_item(self, arguments: dict) -> ToolResult:
        """Removing the last dish would empty the cart, and that needs the user's yes."""
        dish_id = str(arguments.get("dish_id")).strip().upper()
        if dish_id in self.removed_ids and arguments.get("quantity") == 0:
            # Code took it out already.
            return ToolResult(True, self.cart)
        lines = {item["dish_id"]: item for item in self.cart["items"]}
        line, quantity = lines.get(dish_id), arguments.get("quantity")
        would_empty = line and len(lines) == 1 and str(quantity).strip() in ("0", "0.0")
        if would_empty and not asks_to_remove(self.message):
            message = "This would empty the cart. To swap a dish, add the new one first. To empty "
            message += "the cart, call clear_cart, which asks the user."
            return failed("WOULD_EMPTY_CART", message)
        is_more = line and isinstance(quantity, int) and quantity > line["quantity"]
        if is_more and self.costs_too_much(line["unit_price"] * quantity):
            return failed("PRICE_LIMIT", self.explain_limit(line["unit_price"] * quantity))
        return await self.use_tool("update_cart_item", arguments)

    async def track_order(self, arguments: dict) -> ToolResult:
        """The live order is shown below the model's answer."""
        result = await self.use_tool("track_order", arguments)
        if result.ok:
            self.tracked_order = result.body
        return result

    async def preview_order(self, arguments: dict) -> ToolResult:
        note = str(arguments.pop("note", "") or "").strip()
        is_same = self.cart["items"] == self.items_before
        if self.items_before and is_same and wants_another(self.message):
            message = "They asked for something else, but the cart is the same as before. Offer "
            return failed("NOTHING_CHANGED", message + "different dishes with offer_dishes.")
        result = await self.use_tool("preview_order", arguments)
        if result.ok:
            if note:
                items = result.body["cart"]["items"]
                new_items = [item for item in items if item not in self.items_before]
                await self.say_checked(self.keep_true_spice(note, new_items or items), "")
            await self.emit({"type": "cart", "cart": result.body["cart"]})
            removed = cards.list_removed(self.items_before, result.body["cart"]["items"])
            left_out = self.count_left_out(result.body["cart"]["items"])
            card = cards.preview_card(result.body, self.phrases, left_out)
            card["removed"] = removed
            await self.hold_order(result.body["confirmation_id"], card)
        return result

    async def add_to_cart(self, arguments: dict) -> ToolResult:
        """Ask before a dish from another restaurant pushes out the ones in the cart."""
        dish_id = str(arguments.get("dish_id")).strip().upper()
        # Looked up first, because a new allergy in this call empties the list.
        dish = self.find_seen_dish(dish_id)
        quantity = read_count(arguments.get("quantity"))
        if wants_ideas(self.message):
            message = "They want to see ideas first. Call offer_dishes and let them choose."
            return await self.refuse_add("SHOW_OPTIONS_FIRST", message, arguments)
        if dish_id in self.substitutes and dish_id not in self.list_offered_before():
            message = f"They asked for {self.not_found}, which was not found. This is another "
            message += "dish, so call offer_dishes and let them choose."
            return await self.refuse_add("NOT_ASKED_FOR", message, arguments)
        if self.is_too_spicy(dish):
            return await self.refuse_add("TOO_SPICY", self.explain_spice(), arguments)
        if any(item["dish_id"] == dish_id for item in self.cart["items"]):
            message = "This dish is already in the cart. If they want more of it, call "
            message += "update_cart_item with the new quantity. Otherwise pick another dish."
            return await self.refuse_add("ALREADY_IN_CART", message, arguments)
        if dish and self.costs_too_much(dish["price"] * quantity):
            message = self.explain_limit(dish["price"] * quantity)
            return await self.refuse_add("PRICE_LIMIT", message, arguments)
        wants_new_cart = arguments.pop("replace_cart", False) is True
        result = await self.use_tool("add_to_cart", arguments)
        if result.error_code == "DIFFERENT_RESTAURANT" and wants_new_cart:
            pending = {"action": "add_to_cart", "arguments": {**arguments, "replace_cart": True}}
            await self.wait_for_yes(pending, self.ask_to_replace(dish, quantity))
        if result.ok:
            await self.keep_named_price()
        return result

    def ask_to_replace(self, dish: dict | None, quantity: int) -> dict:
        return cards.replace_card(dish, quantity, self.cart.get("restaurant_name"), self.phrases)

    async def keep_named_price(self) -> None:
        """'A dosa under 300' limits the order, even when the model only filtered by the price."""
        was_named = str(self.dish_limit) in list_amounts(self.message)
        if was_named and self.price_limit is None and self.cart["total"] <= self.dish_limit:
            await self.use_tool("save_limits", {"max_total": self.dish_limit})

    async def refuse_add(self, code: str, message: str, arguments: dict) -> ToolResult:
        """Refuse before anything changes, but still save an allergy or diet sent with it."""
        names = ("diet", "exclude_allergens")
        limits = {name: arguments[name] for name in names if arguments.get(name)}
        if limits:
            saved = await self.use_tool("save_limits", limits)
            if not saved.ok:
                return saved
        return failed(code, message)

    def costs_too_much(self, total: int) -> bool:
        return self.price_limit is not None and total > self.price_limit

    def explain_limit(self, total: int) -> str:
        message = f"That costs Rs {total}, above the user's limit of Rs {self.price_limit}. The "
        message += "cart did not change. Tell them, and offer something that fits. If they raised "
        return message + "or dropped the limit, call save_limits first."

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
        return self.seen_dishes.get(dish_id) or self.list_offered_before().get(dish_id)

    async def ask_to_remove_allergy(self, arguments: dict) -> ToolResult:
        """Only an allergy named in chat can be taken back here, and only after a yes."""
        given = arguments.get("allergens")
        names = [str(name) for name in given] if isinstance(given, list) else []
        avoided = self.cart.get("applied_allergens", [])
        named = read_taken_back(names, avoided)
        if named is None:
            return failed("NOT_CLEAR", f"This is not clear. Send one of these names: {avoided}.")
        if set(named) & set(find_named_allergies(self.message)):
            message = "They just named this allergy, maybe for someone who shares the food. It "
            message += "stays on for this order. Tell them so, and go on."
            return failed("JUST_NAMED", message)
        if named and set(named) <= self.taken_back:
            return failed("ALREADY_DONE", "This was just taken back and the user was told. Go on.")
        saved = self.context.get("saved_allergies", [])
        removed = [name for name in named if name in avoided and name not in saved]
        if not removed and set(named) & set(saved):
            message = "This allergy is saved in Account, and only they can change it there. It is "
            message += "still avoided. Tell them, and offer dishes that are safe."
            return failed("SAVED_IN_ACCOUNT", message)
        if not removed:
            message = f"That is not avoided in this chat. Avoided now: {avoided}. Go on."
            return failed("NOT_AVOIDED", message)
        still_avoided = [name for name in avoided if name not in removed]
        card = cards.remove_allergy_card(removed, still_avoided, self.phrases)
        pending = {"action": "remove_allergy", "arguments": {"allergens": removed}}
        await self.wait_for_yes(pending, card)
        return ToolResult(True, {})

    async def hold_action(self, name: str, arguments: dict) -> ToolResult:
        """Ask for a yes before anything that cannot be undone or makes the order less safe."""
        if name == "remove_allergy":
            return await self.ask_to_remove_allergy(arguments)
        if name == "clear_cart":
            if self.was_cleared:
                return failed("ALREADY_CLEARED", "The cart is already empty. Answer the user now.")
            is_whole_cart = re.search(r"cart|everything|\ball\b|\bsab\b", self.message.lower())
            if asks_to_remove(self.message) and not is_whole_cart and self.cart["items"]:
                message = "They want one dish out. Call update_cart_item with quantity 0. Their "
                return failed("ONE_DISH", message + "limits stay.")
            arguments = {}
            card = cards.clear_card(self.phrases)
        else:
            found = await self.use_tool("track_order", arguments)
            if not found.ok:
                return found
            order = found.body
            if not order["can_cancel"]:
                message = f"This order is {order['status']} and can no longer be cancelled."
                return failed("CANNOT_CANCEL", message)
            arguments = {"order_id": order["order_id"]}
            card = cards.cancel_card(order, self.phrases)
        await self.wait_for_yes({"action": name, "arguments": arguments}, card)
        return ToolResult(True, {})
