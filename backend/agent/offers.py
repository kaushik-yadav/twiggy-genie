from backend.agent import cards
from backend.agent.dish_wishes import (
    drop_same_restaurant,
    find_dish_elsewhere,
    is_poor_swap,
    says_none,
    wants_swap,
)
from backend.agent.menu_words import is_on_menu, is_restaurant_name
from backend.agent.replies import points_at_choices, wants_another, wants_ideas
from backend.agent.tools import ToolResult, failed
from backend.agent.turn import WANTS_ELSEWHERE, Turn, read_count


class Offers(Turn):
    """Questions and dishes to choose from. The cart never changes here."""

    async def ask_user(self, arguments: dict) -> ToolResult:
        question = str(arguments.get("question") or "").strip()
        if not self.can_ask:
            return failed("ALREADY_ASKED", "You asked last time. Decide or offer dishes now.")
        if not question:
            return failed("INVALID_INPUT", "Send a question.")
        self.asked = True
        self.finished = True
        await self.tell_missing_place(question)
        await self.say_checked(question, self.phrases.get("what_to_eat"))
        given = arguments.get("choices")
        choices = [str(choice) for choice in given] if isinstance(given, list) else []
        choices = [name for name in choices if is_on_menu(name) or is_restaurant_name(name)]
        if points_at_choices(question):
            choices = choices or self.found.similar_names
        if choices:
            await self.show(cards.question_card(choices[:4]))
        return ToolResult(True, {})

    async def offer_dishes(self, arguments: dict) -> ToolResult:
        """Show dishes from the server's own results. Ids the model made up are refused."""
        dish_ids = arguments.get("dish_ids")
        wanted = [str(dish_id) for dish_id in dish_ids] if isinstance(dish_ids, list) else []
        unknown = [dish_id for dish_id in wanted if dish_id not in self.found.dishes]
        if unknown or not wanted:
            message = f"Search first. These ids were not found this turn: {unknown}"
            return failed("UNKNOWN_DISHES", message)
        if wants_another(self.message):
            wanted = [dish_id for dish_id in wanted if dish_id not in self.list_shown_ids()]
        if not wanted:
            message = "They saw these already and asked for something else. Offer other dishes, or "
            return failed("ALREADY_SHOWN", message + "say that there are no others.")
        dishes = cards.drop_other_sizes([self.found.dishes[dish_id] for dish_id in wanted])
        if any(map(self.is_too_spicy, dishes)):
            return failed("TOO_SPICY", self.explain_spice())
        if self.skipped_own_restaurant(dishes):
            message = f"Their dish is from {self.cart['restaurant_name']}, and you have not read "
            message += f"its menu. Call get_menu with {self.cart['restaurant_id']} first. Only "
            message += "offer dishes from elsewhere if nothing there fits."
            return failed("READ_THAT_MENU", message)
        if self.overlooks_milder(dishes):
            self.was_pointed_home = True
            message = (
                f"Their restaurant has milder dishes too.{self.point_at_milder()} Swap to one, "
            )
            return failed("SAME_RESTAURANT_FIRST", message + "so that they keep one restaurant.")
        portions = read_count(arguments.get("portions"))
        too_expensive = [dish["name"] for dish in dishes if self.is_too_expensive(dish, portions)]
        if too_expensive:
            message = f"Above the user's limit for {portions} portions: "
            message += f"{too_expensive}. Offer cheaper ones. If the user changed or dropped the "
            message += "limit, call save_limits first."
            return failed("PRICE_LIMIT", message)
        self.finished = True
        shown = self.leave_out_sides(dishes)[:5]
        if wants_ideas(self.message):
            shown = self.vary_dishes(shown, portions)
        is_close = all(dish["dish_id"] in self.found.substitutes for dish in shown)
        options = self.phrases.get("close_options" if is_close else "some_options")
        # The model's sentence may be about a dish that was replaced.
        message = options if shown != dishes[:5] else str(arguments.get("message") or options)
        if all(dish["restaurant_name"] != self.cart.get("restaurant_name") for dish in shown):
            message = drop_same_restaurant(message)
        kept = self.keep_true(message, shown)
        if is_close and kept != message and not says_none(kept):
            # The part that was cut may have said that their dish was not found.
            kept = options
        message = kept or options
        shown, one_restaurant = self.explain_one_restaurant(shown)
        if not self.found.is_sorted_by_wish:
            shown = cards.rank_dishes(shown)
        safety = self.found.describe_offer_safety(shown)
        await self.say_checked(
            self.explain_only_dish(shown, safety) or message,
            options,
        )
        await self.say(one_restaurant)
        await self.show(cards.offer_card(shown, safety, portions))
        return ToolResult(True, {})

    def leave_out_sides(self, dishes: list[dict]) -> list[dict]:
        """Rice in place of a curry is only shown when nothing better was found."""
        mains = [dish for dish in dishes if not self.is_side(dish)]
        if self.spice_limit is None or len(mains) == len(dishes):
            return dishes
        found = [
            dish
            for dish in self.found.dishes.values()
            if not self.is_side(dish) and not self.is_too_spicy(dish) and dish not in mains
        ]
        fitting = [dish for dish in found if not self.is_too_expensive(dish, 1)]
        better = cards.drop_other_sizes([*mains, *cards.rank_dishes(fitting)])
        return better[: len(dishes)] or dishes

    def is_side(self, dish: dict) -> bool:
        return is_poor_swap(self.message, dish, self.items_before)

    def skipped_own_restaurant(self, dishes: list[dict]) -> bool:
        """A milder dish from the same restaurant can be swapped in without losing the cart."""
        if self.spice_limit is None or not self.cart["items"]:
            return False
        was_read = self.cart["restaurant_id"] in self.found.menus_read
        return self.are_all_elsewhere(dishes) and not was_read

    def overlooks_milder(self, dishes: list[dict]) -> bool:
        """Said once, because the model may have a reason to show the others."""
        if self.was_pointed_home or WANTS_ELSEWHERE.search(self.message.lower()):
            return False
        is_swap = wants_swap(self.message) and self.are_all_elsewhere(dishes)
        return is_swap and bool(self.list_milder_mains())

    def are_all_elsewhere(self, dishes: list[dict]) -> bool:
        own = self.cart.get("restaurant_name")
        return all(dish["restaurant_name"] != own for dish in dishes)

    def vary_dishes(self, dishes: list[dict], portions: int) -> list[dict]:
        """Replace a second size of the same dish with another dish from the same search."""
        source = self.found.sources[dishes[0]["dish_id"]]
        if "restaurants" not in source:
            return dishes
        old_ids = self.list_shown_ids() if wants_another(self.message) else []
        others = [
            dish
            for dish_id, dish in self.found.dishes.items()
            if self.found.sources[dish_id] is source
            and dish_id not in old_ids
            and dish not in dishes
            and not self.is_too_spicy(dish)
            and not self.is_too_expensive(dish, portions)
        ]
        return cards.pick_different([*dishes, *cards.rank_dishes(others)], len(dishes))

    def explain_one_restaurant(self, dishes: list[dict]) -> tuple[list[dict], str]:
        """Say why a dish from elsewhere cannot just join the cart, and still let them pick it."""
        old = self.cart.get("restaurant_name")
        if not self.cart["items"] or not old:
            return dishes, ""
        if any(dish["restaurant_name"] != old for dish in dishes):
            return dishes, self.phrases.get("one_restaurant", old=old)
        elsewhere = find_dish_elsewhere(self.message, list(self.found.dishes.values()), old)
        if elsewhere is None or self.is_too_expensive(elsewhere, 1):
            return dishes, ""
        name = elsewhere["name"].split(" (")[0]
        text = self.phrases.get("only_elsewhere", dish=name, old=old)
        return [*dishes[:4], elsewhere], text

    def explain_only_dish(self, dishes: list[dict], safety: dict) -> str:
        """Three restaurants with one dish are no real choice, so say why nothing else is there."""
        only_dish = self.found.sources[dishes[0]["dish_id"]].get("only_dish")
        count = safety["left_out_for_allergy"] + safety["left_out_for_diet"]
        names = {dish["name"].split(" (")[0] for dish in dishes}
        if names != {only_dish} or not count:
            return ""
        limits = cards.name_limits(safety["diets"], safety["allergens"])
        return self.phrases.get("only_dish", dish=only_dish, count=count, limits=limits)

    def find_best_dishes(self, found: dict, sort_by: str | None, portions: int) -> list[dict]:
        """Different dishes of one search, best first, without the ones they know already."""
        old_ids = {item["dish_id"] for item in self.cart["items"]}
        if wants_another(self.message):
            old_ids |= set(self.list_shown_ids())
        dishes = [
            dish
            for dish_id, dish in self.found.dishes.items()
            if self.found.sources[dish_id] is found
            and dish_id not in old_ids
            and not self.is_too_expensive(dish, portions)
        ]
        return cards.pick_different(cards.sort_dishes(dishes, sort_by), len(dishes))
