import re

from backend.agent import cards
from backend.agent.cart_calls import CartCalls
from backend.agent.guard import is_other_script
from backend.agent.llm import ToolCall
from backend.agent.menu_words import (
    find_missing_words,
    find_restaurants,
    is_dish_name,
    is_from_name,
    names_a_price,
    only_names_veg_dishes,
)
from backend.agent.replies import (
    asks_to_remove,
    is_vague,
    only_points_back,
    wants_another,
    wants_ideas,
)
from backend.agent.tools import PLACE_ORDER, ToolResult, failed
from backend.agent.turn import MAX_TOOL_CALLS, is_amount, read_count
from backend.services.allergens import (
    find_named_allergies,
    is_said_to_avoid,
    normalise_allergens,
    read_taken_back,
)
from backend.services.search_words import DIET_WORDS
from backend.services.words import split_words

# Filters that say what someone feels like. A saved diet or allergy does not.
WISHES = (
    "cuisine", "max_price", "min_rating", "max_eta_minutes", "min_spice", "max_spice",
)  # fmt: skip


def wants_choices(message: str) -> bool:
    return wants_ideas(message) or wants_another(message)


# Only the word right after it, so that 'a dosa with no peanuts' still wants a dosa.
AVOIDED_FOOD = re.compile(r"\b(?:no|without|avoid|bina|allergic to)\s+(?:any\s+)?([a-z]+)")
# They say when or for whom, not which dish.
OPEN_WORDS = set("food dish meal lunch dinner".split()) | set(DIET_WORDS)


def only_names_diet(message: str) -> bool:
    """'Jain food' is a whole wish. 'Two of those, veg' is about a dish seen before."""
    is_about_seen = re.search(
        r"\b(?:it|this|that|these|those|them|same|isko|wo|woh|yeh?)\b", message
    )
    return not is_about_seen and any(word in DIET_WORDS for word in split_words(message))


def find_wanted_dishes(
    dishes: list[dict], arguments: dict, message: str, cuisines: dict[str, str]
) -> list[dict]:
    """Dishes that surely are what was asked for. Anything less certain is left to the model."""
    words = set(split_words(str(arguments.get("query") or ""))) - OPEN_WORDS
    if not words:
        has_wish = any(arguments.get(name) is not None for name in WISHES)
        return dishes if has_wish or only_names_diet(message.lower()) else []
    named = [dish for dish in dishes if words <= set(split_words(dish["name"]))]
    return named or [
        dish for dish in dishes if words <= set(split_words(cuisines[dish["restaurant_name"]]))
    ]


class ToolCalls(CartCalls):
    """Runs what the model asks for, after our own checks."""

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
        elif call.name == "save_limits" and not call.arguments:
            result = ToolResult(True, {"note": "They named no price, so no limit was saved."})
        elif call.name == "save_limits" and self.is_saved_already(call.arguments):
            result = ToolResult(True, self.cart)
        else:
            result = await self.use_tool(call.name, call.arguments)
        return result

    def clean_arguments(self, name: str, arguments: dict) -> dict:
        """Take out a price read from 'Spice Point 50' and a diet read from 'a veg thali'."""
        cleaned = dict(arguments)
        for limit in ("max_price", "max_total"):
            if is_amount(cleaned.get(limit)) and is_from_name(cleaned[limit], self.message):
                del cleaned[limit]
        if self.has_invented_price(cleaned):
            for limit in ("max_price", "max_total"):
                cleaned.pop(limit, None)
            if name == "search_restaurants":
                cleaned["sort_by"] = "price"
        if name == "search_restaurants" and self.has_invented_cuisine(cleaned):
            del cleaned["cuisine"]
        is_veg = cleaned.get("diet") == "veg"
        if is_veg and only_names_veg_dishes([*self.said_before, self.message]):
            del cleaned["diet"]
            if name == "search_restaurants":
                cleaned["veg_only"] = True
        return cleaned

    def points_at_nothing(self) -> bool:
        """'Make it two' as the very first message, with an empty cart."""
        is_first = not self.said_before and not self.items_before
        return is_first and only_points_back(self.message)

    def has_nothing_to_go_on(self) -> bool:
        return self.can_ask and (is_vague(self.message) or self.points_at_nothing())

    def has_invented_price(self, arguments: dict) -> bool:
        """'Not too expensive' names no price, so a number for it would be a guess."""
        prices = [arguments.get(name) for name in ("max_price", "max_total")]
        new = [price for price in prices if is_amount(price) and not self.is_known_price(price)]
        if self.price_limit is not None:
            # A share of the limit they set, as for two portions.
            return False
        return bool(new) and not names_a_price([*self.said_before, self.message])

    def has_invented_cuisine(self, arguments: dict) -> bool:
        """'Chilli paneer from Desi Darbar 11' names no cuisine, and a wrong one would hide it."""
        cuisine = set(split_words(str(arguments.get("cuisine") or "")))
        said = set(split_words(" ".join([*self.said_before, self.message])))
        if not cuisine or cuisine & said:
            return False
        query = str(arguments.get("query") or "")
        return is_dish_name(query) or bool(query and find_restaurants(self.message))

    def is_known_price(self, price: int) -> bool:
        return price in (self.price_limit, self.dish_limit)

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

    async def search(self, arguments: dict) -> ToolResult:
        """The model says at once what the search is for, so it is not asked again."""
        then = arguments.pop("then", None)
        portions = read_count(arguments.pop("portions", None))
        close_cuisine = arguments.pop("close_cuisine", None)
        order_limit = arguments.pop("max_total", None)
        self.keep_it_milder(arguments)
        if arguments.get("max_price") is None and order_limit is not None:
            # The search only knows a price per dish, and one dish cannot cost more than the order.
            arguments["max_price"] = order_limit
        if self.has_nothing_to_go_on():
            # Also when the model made up a cuisine or a price by itself.
            message = "Their message has nothing to search on. Call ask_user."
            return failed("NOTHING_TO_SEARCH", message)
        result = await self.use_tool("search_restaurants", arguments)
        is_missing = result.ok and then in ("offer", "order") and not result.body["restaurants"]
        if is_missing and self.can_offer_close():
            close = await self.search_close(arguments, close_cuisine, portions, result.body)
            if close:
                await self.offer_close(close, portions, result.body)
        if not result.ok or self.found.not_found:
            return result
        best = self.find_best_dishes(result.body, arguments.get("sort_by"), portions)
        if then == "offer" and best and wants_choices(self.message):
            dish_ids = [dish["dish_id"] for dish in best[:3]]
            await self.offer_dishes({"dish_ids": dish_ids, "portions": portions})
        cuisines = {entry["name"]: entry["cuisine"] for entry in result.body["restaurants"]}
        wanted = find_wanted_dishes(best, arguments, self.message, cuisines)
        wanted = [
            dish for dish in wanted if self.is_as_named(dish, cuisines[dish["restaurant_name"]])
        ]
        if then == "order" and wanted and not self.cart["items"]:
            return await self.order_best(wanted[0], portions, result)
        # 'Chicken biryani' where only other chicken dishes are sold.
        query = str(arguments.get("query") or "")
        is_other = best and all(
            find_missing_words(query, dish["name"], cuisines[dish["restaurant_name"]]) - OPEN_WORDS
            for dish in best
        )
        if then == "order" and is_other and self.can_offer_close():
            await self.offer_close(best, portions, result.body)
        return result

    def can_offer_close(self) -> bool:
        """A cart, a swap or a named restaurant needs the model."""
        is_simple = not self.cart["items"] and self.spice_limit is None
        return is_simple and not self.found.similar_names and not find_restaurants(self.message)

    async def search_close(
        self, arguments: dict, cuisine: object, portions: int, found: dict
    ) -> list[dict]:
        """Nothing fits, so look in the closest cuisine, with the same limits."""
        if cuisine not in found["cuisines_in_city"] or not arguments.get("query"):
            return []
        wider = {name: value for name, value in arguments.items() if name != "query"}
        tries = [{**wider, "cuisine": cuisine}]
        if found["unsafe_dishes"]:
            # An allergy can rule out a whole cuisine.
            tries.append({name: value for name, value in wider.items() if name != "cuisine"})
        for wish in tries:
            close = await self.use_tool("search_restaurants", wish)
            if not close.ok:
                return []
            best = self.find_best_dishes(close.body, wish.get("sort_by"), portions)
            if best:
                return best
        return []

    async def offer_close(self, dishes: list[dict], portions: int, found: dict) -> None:
        """Say that their dish is not there, and show the closest ones."""
        message = self.phrases.get("close_options")
        if found["unsafe_dishes"]:
            diets, allergens = cards.read_limits(found)
            limits = cards.name_limits([diet for diet in diets if diet != "nonveg"], allergens)
            message = self.phrases.get("close_and_safe", limits=limits)
        dish_ids = [dish["dish_id"] for dish in dishes[:3]]
        await self.offer_dishes({"message": message, "dish_ids": dish_ids, "portions": portions})

    def is_as_named(self, dish: dict, cuisine: str) -> bool:
        """Code only adds a dish by itself when nothing they named is missing from it."""
        has_avoided_food = self.list_avoided() & set(split_words(dish["name"]))
        is_other = self.list_missing(dish, cuisine) or self.is_from_elsewhere(dish)
        return not has_avoided_food and not is_other

    def list_avoided(self) -> set[str]:
        return set(split_words(" ".join(AVOIDED_FOOD.findall(self.message.lower()))))

    def list_missing(self, dish: dict, cuisine: str) -> set[str]:
        """What they named and this dish is not, such as 'biryani' for a chicken roll."""
        missing = find_missing_words(self.message, dish["name"], cuisine) - OPEN_WORDS
        # The peanut in 'no peanuts' is not a dish they want.
        return missing - self.list_avoided()

    def keep_it_milder(self, arguments: dict) -> None:
        if self.spice_limit is None:
            return
        given = arguments.get("max_spice")
        limits = [max(self.spice_limit, 0)] + ([given] if is_amount(given) else [])
        arguments["max_spice"] = min(limits)
        arguments.pop("min_spice", None)

    async def order_best(self, dish: dict, portions: int, found: ToolResult) -> ToolResult:
        added = await self.add_to_cart({"dish_id": dish["dish_id"], "quantity": portions})
        if not added.ok:
            # The model goes on from the search, as if it had only looked.
            return found
        await self.say(self.phrases.get("good_match"))
        return await self.preview_order({})

    async def track_order(self, arguments: dict) -> ToolResult:
        """The live order is shown below the model's answer."""
        result = await self.use_tool("track_order", arguments)
        if result.ok:
            self.tracked_order = result.body
        return result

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
