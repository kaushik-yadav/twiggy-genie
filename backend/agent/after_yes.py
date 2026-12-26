from backend.agent import cards
from backend.agent.cart_calls import CartCalls
from backend.agent.replies import only_clears
from backend.agent.tools import PLACE_ORDER
from backend.agent.turn import read_count

# The preview no longer matches the cart, so the user must see a new one.
OUTDATED_PREVIEW = {
    "CONFIRMATION_INVALID", "CONFIRMATION_USED", "CONFIRMATION_EXPIRED", "PREVIEW_OUTDATED"
}  # fmt: skip


class AfterYes(CartCalls):
    """What happens after a yes. No model takes part."""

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
