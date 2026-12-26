from backend.agent import cards
from backend.agent.after_yes import AfterYes
from backend.agent.guard import remove_fake_notes
from backend.agent.history import find_dishes_in_text, history_of_user, read_history
from backend.agent.llm import Message, ModelUnavailable
from backend.agent.model_turn import ModelTurn
from backend.agent.phrases import Phrases, find_language
from backend.agent.replies import (
    asks_for_review,
    asks_open_question,
    asks_to_cancel,
    asks_to_repeat,
    begins_with_no,
    exact_words,
    is_side_question,
    is_weak_yes,
    only_points_back,
    read_goodbye,
    read_new_count,
    read_reply,
)
from backend.agent.tools import PLACE_ORDER
from backend.agent.turn import CART_TOOLS, read_count

# After one of these, a preview shown before may be wrong.
CHANGES = (CART_TOOLS - {"view_cart"}) | {"cancel_order"}


class GenieTurn(AfterYes, ModelTurn):
    """Everything Genie does with one message. Events go to the browser as they happen."""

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
        elif await self.change_count(message, pending):
            return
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
            was_told = last["text"] == self.phrases.get("which_one")
            await self.say(self.phrases.get("which_one_or_none" if was_told else "which_one"))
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

    def is_too_weak(self, message: str, pending: dict) -> bool:
        """A bare 'ok' never places an order. Checking an unsure one again is safe."""
        is_order = pending["action"] == PLACE_ORDER and not pending.get("is_unsure")
        return is_order and is_weak_yes(message)

    def is_order_still_open(self, pending: dict) -> bool:
        """After a side question such as 'how long will it take?', the order still waits."""
        has_changed = any(step["ok"] and step["tool"] in CHANGES for step in self.steps)
        is_answered = self.was_refused or (self.text and not self.text.rstrip().endswith("?"))
        is_same = not (has_changed or self.found.named_limits or self.cards or self.chat.pending)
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

    async def change_count(self, message: str, pending: dict | None) -> bool:
        """'Isko do kar do' for the one dish in the cart. The model often took it for a yes."""
        count = read_new_count(message)
        is_about_order = not pending or pending["action"] == PLACE_ORDER
        was_offered = any(card["type"] == "offer" for card in self.last_answer()["cards"])
        if not (count and only_points_back(message) and is_about_order) or was_offered:
            return False
        await self.load_cart()
        items = self.cart["items"]
        if len(items) != 1 or items[0]["quantity"] == count:
            return False
        arguments = {"dish_id": items[0]["dish_id"], "quantity": count}
        if not (await self.update_cart_item(arguments)).ok:
            # The model explains why, for example a price limit.
            return False
        return (await self.preview_order({})).ok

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
            answer["named"] = find_dishes_in_text(self.text, list(self.found.dishes.values()))
        self.chat.messages = [*self.chat.messages, answer]
