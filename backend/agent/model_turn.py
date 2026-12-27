import asyncio
import inspect
import json
import re

from backend.agent import cards
from backend.agent.dish_wishes import find_dishes_to_remove, find_spice_limit, wants_swap
from backend.agent.guard import find_problem, names_health
from backend.agent.llm import (
    Message,
    ModelReply,
    ModelRequest,
    ToolOutput,
    drop_broken_characters,
)
from backend.agent.menu_words import find_name_numbers
from backend.agent.prompt import INSTRUCTIONS
from backend.agent.replies import (
    claims_options,
    only_promises,
    points_at_choices,
    suggests_more,
    wants_another,
    wants_ideas,
)
from backend.agent.scope import Scope, find_left_out_limits, is_plain_wish
from backend.agent.tool_calls import ToolCalls
from backend.agent.tools import ToolResult, failed, text_for_model
from backend.agent.turn import MAX_TOOL_CALLS
from backend.services.allergens import find_missed_allergies, find_named_allergies, is_said_to_avoid

MAX_MODEL_CALLS = 10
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


class ModelTurn(ToolCalls):
    """Lets the model act, and checks what it wrote before anyone sees it."""

    async def let_model_act(self) -> None:
        """Let the model call tools until it answers or shows something to confirm."""
        last_text = self.last_answer()["text"]
        # Both run at the same time, and nothing is done or shown before the check is back.
        scope_check = asyncio.create_task(self.sort_message(last_text))
        try:
            await self.save_named_allergies()
            await self.add_context()
            if self.has_nothing_to_go_on() and not wants_ideas(self.message):
                await self.ask_what_to_eat()
                return
            await self.run_model(scope_check)
        finally:
            scope_check.cancel()
        if self.was_refused:
            return
        await self.show_similar_names()
        is_unanswered = "?" not in self.text and "?" not in self.message
        if self.found.not_found and not self.cards and is_unanswered:
            await self.say(self.phrases.get("what_instead"))
        await self.tell_cart_changes()
        # A question about the order already names it, so it needs no second card.
        if self.tracked_order and not self.cards:
            await self.show(cards.order_card(self.tracked_order))

    async def ask_what_to_eat(self) -> None:
        """'Something nice' always gets the same question, so no model is needed."""
        self.asked = True
        await self.say(self.phrases.get("what_to_eat"))
        cuisines = self.context.get("cuisines_in_city", [])
        if cuisines:
            await self.show(cards.question_card(cuisines[:4]))

    async def sort_message(self, last_text: str) -> Scope:
        """No check is needed when every word is a dish or a plain word about ordering."""
        if is_plain_wish(self.message):
            return Scope(self.message)
        return await self.find_food(self.message, last_text)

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

    def was_removed(self, line: dict) -> bool:
        return line["dish_id"] in self.removed_ids

    async def show_similar_names(self) -> None:
        """'Did you mean one of these?' always comes with the names."""
        is_named = any(name.lower() in self.text.lower() for name in self.found.similar_names)
        if self.found.similar_names and "?" in self.text and not self.cards and not is_named:
            self.asked = True
            await self.show(cards.question_card(self.found.similar_names[:4]))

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
                await self.tell_missing_place(reply.text)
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
        return self.tools.list_for_model(self.can_ask)

    async def ask_once(self, offered_tools: list[dict]) -> ModelReply:
        reply = await self.ask(ModelRequest(INSTRUCTIONS, list(self.entries), offered_tools))
        reply.text = drop_broken_characters(reply.text)
        for call in reply.tool_calls:
            call.arguments = drop_broken_characters(call.arguments)
        self.usage.add(reply)
        return reply

    def find_reminder(self, answer: str) -> str | None:
        """'I will look that up' or 'here are some options' would leave the user with nothing."""
        if only_promises(answer):
            return PROMISE_NOTE
        # Names of similar restaurants are added below the answer, so those are not missing.
        is_pointing = points_at_choices(answer) and not self.found.similar_names
        if (claims_options(answer) or is_pointing) and not self.cards:
            return NO_OPTIONS_NOTE
        if wants_swap(self.message) and not self.cards and self.list_milder_mains():
            return f"The user did not see that answer.{self.point_at_milder()} Swap to one of them."
        problem = find_problem(answer, self.known_status())
        if problem:
            return f"The user did not see that answer. {problem} Answer again, only about food."
        return None

    def last_message(self) -> str:
        """The whole message, also the part that was left out."""
        return self.chat.messages[-1]["text"]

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
        state += await self.look_for_milder()
        missed = find_missed_allergies(self.message, self.cart.get("applied_allergens", []), [])
        named = [name for name in missed if is_said_to_avoid(name, [self.message])]
        if named:
            state += f"\nThis message may name an allergy: {named}. If it does, call save_limits."
        # Placed just before the user's message, so the longer part before it can be cached.
        position = max(i for i, entry in enumerate(self.entries) if entry.role == "user")
        self.entries.insert(position, Message("note", state))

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

    async def look_for_milder(self) -> str:
        """Code reads the menu for a swap, because the model often gave up without looking."""
        restaurant_id = self.cart.get("restaurant_id")
        is_possible = self.spice_limit is not None and self.spice_limit >= 0
        if not (is_possible and restaurant_id and wants_swap(self.message)):
            return ""
        if restaurant_id not in self.found.menus_read:
            await self.use_tool("get_menu", {"restaurant_id": restaurant_id})
        if self.list_milder_mains():
            return f"\nThe menu of that restaurant is read already.{self.point_at_milder()}"
        text = "\nNo main dish of that restaurant is milder. Say so, then search the others with "
        return text + "max_spice and show what fits with offer_dishes. Leave the cart alone."
