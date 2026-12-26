from backend.agent import cards
from backend.agent.dish_wishes import is_same_dish
from backend.agent.menu_words import list_amounts
from backend.agent.offers import Offers
from backend.agent.replies import asks_to_remove, wants_another, wants_ideas
from backend.agent.tools import SHOW_ORDER, ToolResult, failed
from backend.agent.turn import read_count


class CartCalls(Offers):
    """The rules around each change to the cart, and the preview."""

    async def change_cart(self, name: str, arguments: dict) -> ToolResult:
        """With a note, the order is shown right after, which saves one call to the model."""
        note = arguments.pop(SHOW_ORDER, "")
        change = self.add_to_cart if name == "add_to_cart" else self.update_cart_item
        result = await change(arguments)
        if result.ok and note and self.cart["items"]:
            return await self.preview_order({"note": note})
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
        if dish_id in self.found.substitutes and dish_id not in self.list_offered_before():
            message = (
                f"They asked for {self.found.not_found}, which was not found. This is another "
            )
            message += "dish, so call offer_dishes and let them choose."
            return await self.refuse_add("NOT_ASKED_FOR", message, arguments)
        if self.is_from_elsewhere(dish):
            named = " or ".join(self.find_named_restaurants())
            message = f"They want it from {named}. Search with that restaurant's name, or read "
            message += "its menu. If it is not there, say so and call offer_dishes."
            return await self.refuse_add("OTHER_RESTAURANT", message, arguments)
        if self.spice_limit is not None and dish:
            if is_same_dish(self.message, dish, self.items_before):
                message = "They want a different dish, and this is the same one. Pick another."
                return await self.refuse_add("SAME_DISH", message, arguments)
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
            left_out = self.found.count_left_out(result.body["cart"]["items"])
            card = cards.preview_card(result.body, self.phrases, left_out)
            card["removed"] = removed
            await self.hold_order(result.body["confirmation_id"], card)
        return result
