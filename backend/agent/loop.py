import json
import re
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field

from backend.agent import cards
from backend.agent.llm import (
    Entry,
    Message,
    ModelReply,
    ModelRequest,
    ModelUnavailable,
    TextRestart,
    ToolCall,
    ToolOutput,
    ask_model,
    drop_broken_characters,
)
from backend.agent.phrases import Phrases, is_hinglish
from backend.agent.prompt import INSTRUCTIONS
from backend.agent.replies import asks_to_repeat, only_promises, read_reply
from backend.agent.tools import PLACE_ORDER, ToolResult, TwiggyTools, failed, text_for_model
from backend.models import Chat
from backend.services.allergens import (
    find_missed_allergies,
    find_named_allergies,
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

Emit = Callable[[dict], Awaitable[None]]
AskModel = Callable[[ModelRequest], AsyncIterator[str | TextRestart | ModelReply]]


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
        if message["text"]:
            entries.append(Message(message["role"], message["text"]))
        for card in message.get("cards", []):
            entries.append(Message("note", cards.describe_card(card)))
    return entries


def is_amount(value: object) -> bool:
    """True for a real number of rupees. In Python, True also counts as an int."""
    return isinstance(value, int) and not isinstance(value, bool)


def read_count(value: object) -> int:
    """A quantity from the model. The server checks it properly later."""
    return value if isinstance(value, int) and value > 0 else 1


def history_of_user(messages: list[dict]) -> list[dict]:
    return [entry for entry in messages if entry["role"] == "user"]


class GenieTurn:
    """Everything Genie does with one message. Events go to the browser as they happen."""

    def __init__(
        self,
        chat: Chat,
        context: dict,
        tools: TwiggyTools,
        emit: Emit,
        ask: AskModel = ask_model,
    ):
        self.chat = chat
        self.context = context
        self.tools = tools
        self.emit = emit
        self.ask = ask
        self.usage = Usage()
        self.can_ask = not chat.asked_last_turn
        self.asked = False
        self.finished = False
        self.was_cleared = False
        self.text = ""
        self.cards: list[dict] = []
        self.steps: list[dict] = []
        self.seen_dishes: dict[str, dict] = {}
        self.named_limits: tuple | None = None
        # For the whole order, and for one dish in a search.
        self.price_limit: int | None = None
        self.dish_limit: int | None = None
        self.tracked_order: dict | None = None
        # What a search did not find, and the other dishes found after that.
        self.not_found = ""
        self.substitutes: set[str] = set()
        self.substitute_restaurants: set[str] = set()
        self.cart: dict = {"items": []}
        self.items_before: list[dict] = []
        self.entries: list[Entry] = []
        self.message = ""
        self.said_before: list[str] = []
        self.phrases = Phrases()

    async def run(self, message: str) -> None:
        """Handle a waiting yes or no in code first. Everything else goes to the model."""
        # Taken off now, so a yes only ever answers the message right before it.
        pending, self.chat.pending = self.chat.pending, None
        history = read_history(self.chat.messages)
        self.message = message
        self.said_before = [entry["text"] for entry in history_of_user(self.chat.messages)]
        self.phrases = Phrases(is_hinglish([*self.said_before, message]))
        self.chat.messages = [*self.chat.messages, {"role": "user", "text": message}]
        self.entries = [*history, Message("user", message)]
        try:
            await self.answer(message, pending)
        except ModelUnavailable:
            await self.say("I cannot think right now. Please try again in a moment.")
        finally:
            self.save_answer()

    async def answer(self, message: str, pending: dict | None) -> None:
        if not pending and self.can_say_no() and read_reply(message, "offer") == "no":
            await self.say(self.phrases.get("none_of_those"))
            return
        if asks_to_repeat(message) and await self.repeat_answer(pending):
            return
        reply = read_reply(message, pending["action"]) if pending else None
        if reply == "no":
            text = self.phrases.get(f"no_to_{pending['action']}")
            if pending.get("is_unsure"):
                text = "Okay, I will not send it again. Please check Past orders to see if it "
                text += "went through the first time."
            await self.say(text)
            return
        if reply == "yes":
            await self.carry_out(pending)
        if not self.finished:
            await self.let_model_act()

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
        self.chat.messages = [*self.chat.messages, answer]

    async def say(self, text: str) -> None:
        """Show text written by our code, or passed to one of our own tools."""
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
        step = {"id": len(self.steps), "tool": name, "label": cards.describe_step(name, arguments)}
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

    def remember_search(self, arguments: dict, body: dict) -> None:
        """After a search finds nothing, dishes the user did not name are only substitutes."""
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
                    self.seen_dishes[dish["dish_id"]] = shown

    # What happens after a yes

    async def carry_out(self, pending: dict) -> None:
        """Do what the user said yes to, with exactly the arguments they were asked about."""
        if pending["action"] == PLACE_ORDER:
            await self.place_order(pending)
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
            foods = cards.name_foods(pending["arguments"]["allergens"])
            done = f"Dishes with {foods} are allowed again. The cart did not change."
        self.note(f"The user said yes. {done} Finish what they asked for before that, if anything.")

    def only_asked_to_clear(self) -> bool:
        """'Clear my cart' is done after the yes, but 'start over with a pizza' is not."""
        return bool(self.said_before) and read_reply(self.said_before[-1], "clear_cart") == "yes"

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
            await self.say(
                "Twiggy did not answer, so I am not sure the order went through. "
                "Reply yes to check again. It cannot be ordered twice."
            )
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
        await self.say(
            "The order changed or the preview expired, so nothing is ordered yet. "
            "Please check it again."
        )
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
        await self.save_named_allergies()
        await self.add_context()
        await self.run_model()
        if self.not_found and not self.cards and "?" not in self.text:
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

    async def tell_cart_changes(self) -> None:
        """A preview shows the cart. Without one, a changed cart is said in words."""
        items = self.cart["items"]
        if items and items != self.items_before and not self.chat.pending:
            await self.say(self.phrases.get("cart_now", items=cards.list_items(items)))
            total = self.cart["total"]
            if self.costs_too_much(total):
                limit = cards.rupees(self.price_limit)
                await self.say(
                    self.phrases.get("above_limit", total=cards.rupees(total), limit=limit)
                )

    async def run_model(self) -> None:
        was_reminded = False
        for number in range(1, MAX_MODEL_CALLS + 1):
            is_last = number == MAX_MODEL_CALLS or self.usage.tool_calls >= MAX_TOOL_CALLS
            offered_tools = [] if is_last else self.tools.list_for_model(self.can_ask)
            text_before = self.text
            reply = await self.ask_and_stream(offered_tools)
            self.entries.append(reply)
            can_remind = not is_last and not was_reminded and not reply.tool_calls
            if can_remind and only_promises(reply.text):
                was_reminded = True
                await self.take_back_promise(text_before)
                continue
            for call in reply.tool_calls:
                text = await self.handle_call(call)
                self.entries.append(ToolOutput(call, text))
                if self.finished:
                    return
            if not reply.tool_calls or is_last:
                break
        if not self.text:
            await self.say("Sorry, I could not finish that. Could you say it another way?")

    async def take_back_promise(self, text_before: str) -> None:
        """'I will look that up' with no tool call would leave the user waiting for nothing."""
        self.text = text_before
        await self.emit({"type": "text_reset", "text": text_before})
        self.note(
            "You said what you will do, but your turn ends with your answer, so nothing would "
            "happen. The user did not see it. Do it now with the tools, or call ask_user if you "
            "cannot go on without the user."
        )

    async def add_context(self) -> None:
        """Tell the model the real cart, so 'make it two' never works on a remembered one."""
        cart = await self.tools.call("view_cart", {})
        if cart.ok:
            self.cart = cart.body
            self.items_before = cart.body["items"]
            self.price_limit = cart.body["max_total"]
        facts = json.dumps(self.context, ensure_ascii=False)
        state = f"User: {facts}\nCart now: {text_for_model(cart)}"
        if not self.can_ask:
            state += "\nYou asked a question last time. Do not ask again: act or offer dishes."
        if find_named_allergies(self.message):
            state += "\nThe allergy in this message is saved already."
        if self.cart["items"]:
            state += "\nThis cart is not ordered yet. A bare 'cancel' means this cart, not an "
            state += "order placed earlier: say that nothing was ordered, and keep the cart."
        if self.phrases.hinglish:
            state += "\nReply in Hinglish, in Latin letters."
        named = find_missed_allergies(self.message, self.cart.get("applied_allergens", []), [])
        if named:
            state += f"\nThis message may name an allergy: {named}. If it does, call save_limits."
        # Placed just before the user's message, so the longer part before it can be cached.
        position = max(i for i, entry in enumerate(self.entries) if entry.role == "user")
        self.entries.insert(position, Message("note", state))

    async def ask_and_stream(self, offered_tools: list[dict]) -> ModelReply:
        request = ModelRequest(INSTRUCTIONS, list(self.entries), offered_tools)
        text_before = self.text
        is_first_part = True
        reply = None
        async for part in self.ask(request):
            if isinstance(part, ModelReply):
                reply = part
                for call in reply.tool_calls:
                    call.arguments = drop_broken_characters(call.arguments)
                continue
            if isinstance(part, TextRestart):
                self.text = text_before
                is_first_part = True
                await self.emit({"type": "text_reset", "text": text_before})
                continue
            part = drop_broken_characters(part)
            if is_first_part and self.text:
                part = f"\n\n{part}"
            is_first_part = False
            self.text += part
            await self.emit({"type": "text", "text": part})
        if reply is None:
            raise ModelUnavailable
        self.usage.add(reply)
        return reply

    async def handle_call(self, call: ToolCall) -> str:
        """Run one call from the model, and return what the model should read."""
        if call.arguments is None:
            result = failed("INVALID_INPUT", "The arguments were not valid JSON.")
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
        elif call.name == "add_to_cart":
            result = await self.add_to_cart(call.arguments)
        elif call.name == "update_cart_item":
            result = await self.update_cart_item(call.arguments)
        elif call.name == "track_order":
            result = await self.track_order(call.arguments)
        elif self.tools.needs_yes(call.name):
            result = await self.hold_action(call.name, call.arguments)
        else:
            result = await self.use_tool(call.name, call.arguments)
        return text_for_model(result)

    async def ask_user(self, arguments: dict) -> ToolResult:
        question = str(arguments.get("question") or "").strip()
        if not self.can_ask:
            return failed("ALREADY_ASKED", "You asked last time. Decide or offer dishes now.")
        if not question:
            return failed("INVALID_INPUT", "Send a question.")
        self.asked = True
        self.finished = True
        await self.say(question)
        given = arguments.get("choices")
        choices = [str(choice) for choice in given] if isinstance(given, list) else []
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
        dishes = cards.drop_other_sizes([self.seen_dishes[dish_id] for dish_id in wanted])
        portions = read_count(arguments.get("portions"))
        too_expensive = [dish["name"] for dish in dishes if self.is_too_expensive(dish, portions)]
        if too_expensive:
            message = f"Above the user's limit for {portions} portions: "
            message += f"{too_expensive}. Offer cheaper ones. If the user changed or dropped the "
            message += "limit, call save_limits first."
            return failed("PRICE_LIMIT", message)
        self.finished = True
        await self.say(str(arguments.get("message") or "Here are some options."))
        await self.show(cards.offer_card(dishes[:5]))
        return ToolResult(True, {})

    def is_too_expensive(self, dish: dict, portions: int) -> bool:
        if self.dish_limit is not None and dish["price"] > self.dish_limit:
            return True
        return self.costs_too_much(dish["price"] * portions)

    async def update_cart_item(self, arguments: dict) -> ToolResult:
        """Removing the last dish would empty the cart, and that needs the user's yes."""
        dish_id = str(arguments.get("dish_id")).strip().upper()
        lines = {item["dish_id"]: item for item in self.cart["items"]}
        line, quantity = lines.get(dish_id), arguments.get("quantity")
        if line and len(lines) == 1 and str(quantity).strip() in ("0", "0.0"):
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
        result = await self.use_tool("preview_order", arguments)
        if result.ok:
            if note:
                await self.say(note)
            await self.emit({"type": "cart", "cart": result.body["cart"]})
            removed = cards.list_removed(self.items_before, result.body["cart"]["items"])
            card = {**cards.preview_card(result.body, self.phrases), "removed": removed}
            await self.hold_order(result.body["confirmation_id"], card)
        return result

    async def add_to_cart(self, arguments: dict) -> ToolResult:
        """Ask before a dish from another restaurant pushes out the ones in the cart."""
        dish_id = str(arguments.get("dish_id")).strip().upper()
        # Looked up first, because a new allergy in this call empties the list.
        dish = self.find_seen_dish(dish_id)
        quantity = read_count(arguments.get("quantity"))
        if dish_id in self.substitutes and dish_id not in self.list_offered_before():
            message = f"They asked for {self.not_found}, which was not found. This is another "
            message += "dish, so call offer_dishes and let them choose."
            return await self.refuse_add("NOT_ASKED_FOR", message, arguments)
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
            await self.wait_for_yes(pending, cards.replace_card(dish, quantity))
        if result.ok:
            await self.keep_named_price()
        return result

    async def keep_named_price(self) -> None:
        """'A dosa under 300' limits the order, even when the model only filtered by the price."""
        numbers = re.findall(r"\d+", self.message.replace(",", ""))
        was_named = str(self.dish_limit) in numbers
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
        """Dishes from earlier offers in this chat, by id."""
        return {
            dish["dish_id"]: dish
            for message in self.chat.messages
            for card in message.get("cards", [])
            if card["type"] == "offer"
            for dish in card["dishes"]
        }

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
            arguments = {}
            card = cards.clear_card()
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
