from backend.agent import cards
from backend.agent.tools import ToolResult
from backend.services.words import split_words


class FoundDishes:
    """What the searches and menus of one message returned."""

    def __init__(self):
        self.dishes: dict[str, dict] = {}
        # The latest search or menu that showed each dish, with the limits it applied.
        self.sources: dict[str, dict] = {}
        self.named_limits: tuple | None = None
        # True when they asked for the cheapest or fastest first.
        self.is_sorted_by_wish = False
        # What a search did not find, and the other dishes found after that.
        self.not_found = ""
        self.substitutes: set[str] = set()
        self.substitute_restaurants: set[str] = set()
        # Restaurants with a name close to the one that was not found.
        self.similar_names: list[str] = []
        self.menus_read: set[str] = set()

    def remember(self, name: str, arguments: dict, result: ToolResult, message: str) -> None:
        self.forget_dishes_after_new_limits(arguments)
        if result.ok and name == "search_restaurants":
            self.remember_search(arguments, result.body, message)
        if result.ok and name == "get_menu":
            self.remember_menu(result.body)
        self.remember_dishes(result)

    def remember_search(self, arguments: dict, body: dict, message: str) -> None:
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
        was_named = words and words <= set(split_words(message)) and not is_broader
        if self.not_found and not was_named:
            for entry in body["restaurants"]:
                self.substitute_restaurants.add(entry["restaurant_id"])
                self.add_substitutes(entry["top_dishes"])

    def remember_menu(self, body: dict) -> None:
        self.menus_read.add(body["restaurant"]["restaurant_id"])
        if body["restaurant"]["restaurant_id"] in self.substitute_restaurants:
            self.add_substitutes(body["dishes"])

    def add_substitutes(self, dishes: list[dict]) -> None:
        self.substitutes |= {dish["dish_id"] for dish in dishes} - self.dishes.keys()

    def forget_dishes_after_new_limits(self, arguments: dict) -> None:
        """Dishes found before a new allergy or diet was named may not be safe any more."""
        limits = (arguments.get("diet"), arguments.get("exclude_allergens"))
        if any(limits) and limits != self.named_limits:
            self.named_limits = limits
            self.dishes.clear()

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
                    self.dishes[dish["dish_id"]] = shown
                    self.sources[dish["dish_id"]] = body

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
