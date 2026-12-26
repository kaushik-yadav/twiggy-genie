import re

from backend.agent.cart_warnings import translate_warning
from backend.agent.phrases import Phrases
from backend.services.allergens import untracked_allergens

DISH_FIELDS = (
    "dish_id", "name", "price", "veg_type", "spice_level", "allergens", "eta_minutes", "rating",
    "prep_minutes",
)  # fmt: skip
CART_FIELDS = (
    "restaurant_name", "items", "total", "eta_minutes", "applied_diets", "applied_allergens",
    "max_total", "distance_km",
)  # fmt: skip


def rupees(amount: int) -> str:
    return f"Rs {amount:,}"


def preview_card(preview: dict, phrases: Phrases, left_out: dict[str, int] | None = None) -> dict:
    """The order as the server sees it. The confirmation id is left out on purpose."""
    cart = {name: preview["cart"][name] for name in CART_FIELDS}
    question = phrases.get("ask_order", total=rupees(cart["total"]))
    return {
        "type": "preview",
        "cart": cart,
        "delivery_address": preview["delivery_address"],
        "warnings": [translate_warning(text, phrases.language) for text in preview["warnings"]],
        "safety": describe_safety(cart["applied_diets"], cart["applied_allergens"], left_out or {}),
        "question": question,
    }


def drop_other_sizes(dishes: list[dict]) -> list[dict]:
    """'Pani Puri (Large)' beside 'Pani Puri' from one restaurant is no real choice."""
    different = {}
    for dish in dishes:
        dish_name = dish["name"].split(" (")[0]
        different.setdefault((dish["restaurant_name"], dish_name), dish)
    return list(different.values())


def list_removed(before: list[dict], after: list[dict]) -> list[str]:
    """Portions that left the cart during this turn, so no change goes unnoticed."""
    kept = {item["dish_id"]: item["quantity"] for item in after}
    removed = [(item, item["quantity"] - kept.get(item["dish_id"], 0)) for item in before]
    return [f"{quantity} x {item['name']}" for item, quantity in removed if quantity > 0]


def second_preview_card(card: dict, phrases: Phrases) -> dict:
    question = phrases.get("ask_order_again", total=rupees(card["cart"]["total"]))
    return {**card, "question": question, "is_second_check": True}


def read_limits(body: dict) -> tuple[list[str], list[str]]:
    """The diets and allergens that a search or a menu applied."""
    if "applied_limits" in body:
        return body["applied_limits"]["diets"], body["applied_limits"]["allergens"]
    return body["applied_diets"], body["applied_allergens"]


def describe_safety(diets: list[str], allergens: list[str], left_out: dict[str, int]) -> dict:
    """What was checked, and how many dishes that kept out. Foods without labels are not claimed."""
    unlabelled = untracked_allergens(allergens)
    return {
        "diets": [diet for diet in diets if diet not in ("nonveg", "vegan")],
        "allergens": [name for name in allergens if name not in unlabelled],
        "left_out_for_allergy": left_out.get("allergen_conflict", 0),
        "left_out_for_diet": left_out.get("diet_conflict", 0),
    }


def rank_dishes(dishes: list[dict]) -> list[dict]:
    """Best first, by stars, waiting time and price."""
    return sorted(
        dishes,
        key=lambda dish: dish["eta_minutes"] / 30 + dish["price"] / 1000 - dish["rating"],
    )


def sort_dishes(dishes: list[dict], sort_by: str | None) -> list[dict]:
    """As the user wishes, or best first."""
    measures = {
        "rating": lambda dish: -dish["rating"],
        "eta": lambda dish: dish["eta_minutes"],
        "price": lambda dish: dish["price"],
    }
    if sort_by not in measures:
        return rank_dishes(dishes)
    return sorted(dishes, key=measures[sort_by])


def pick_different(dishes: list[dict], count: int) -> list[dict]:
    """One of each kind of dish first. The same dish again only fills up what is left."""
    first_of_kind = {}
    for dish in dishes:
        first_of_kind.setdefault(dish["name"].split(" (")[0], dish)
    different = list(first_of_kind.values())
    chosen_ids = {dish["dish_id"] for dish in different}
    repeated = [dish for dish in dishes if dish["dish_id"] not in chosen_ids]
    return (different + repeated)[:count]


def name_strengths(dishes: list[dict]) -> list[dict]:
    """Say what each dish is best at, so that choosing takes one look."""
    if len(dishes) < 2:
        return dishes
    best = {
        "Top rated": lambda dish: -dish["rating"],
        "Fastest": lambda dish: dish["eta_minutes"],
        "Cheapest": lambda dish: dish["price"],
    }
    strengths = {dish["dish_id"]: [] for dish in dishes}
    for name, measure in best.items():
        first, second = sorted(dishes, key=measure)[:2]
        if measure(first) != measure(second):
            strengths[first["dish_id"]].append(name)
    return [{**dish, "best_at": strengths[dish["dish_id"]]} for dish in dishes]


def offer_card(dishes: list[dict], safety: dict, portions: int = 1) -> dict:
    return {
        "type": "offer",
        "dishes": name_strengths(dishes),
        "safety": safety,
        "portions": portions,
    }


def find_tapped_dish(message: str, card: dict | None) -> dict | None:
    """The buttons on offered dishes send 'Number 2, Paneer Tikka'. Both parts must match."""
    parts = re.fullmatch(r"Number (\d), (.+)", message)
    if not parts or not card:
        return None
    position = int(parts[1]) - 1
    dishes = card["dishes"]
    if not 0 <= position < len(dishes) or dishes[position]["name"] != parts[2]:
        return None
    return dishes[position]


def name_limits(diets: list[str], allergens: list[str], max_total: int | None = None) -> str:
    """For example 'no peanut, only jain food, at most Rs 150'."""
    parts = [f"no {name.replace('_', ' ')}" for name in allergens]
    parts += [f"only {diet} food" for diet in diets]
    if max_total:
        parts.append(f"at most {rupees(max_total)}")
    return ", ".join(parts)


def question_card(choices: list[str]) -> dict:
    return {"type": "question", "choices": choices}


def order_card(order: dict) -> dict:
    return {"type": "order", "order": order}


def cancel_card(order: dict, phrases: Phrases) -> dict:
    total = rupees(order["total"])
    question = phrases.get("ask_cancel", total=total, restaurant=order["restaurant_name"])
    return {"type": "action", "action": "cancel_order", "question": question}


def clear_card(phrases: Phrases) -> dict:
    """Say what happens to the allergies, because losing one is dangerous."""
    return {"type": "action", "action": "clear_cart", "question": phrases.get("ask_clear")}


def remove_allergy_card(removed: list[str], still_avoided: list[str], phrases: Phrases) -> dict:
    kept = phrases.get("still_avoided", foods=name_foods(still_avoided)) if still_avoided else ""
    question = phrases.get("ask_remove_allergy", foods=name_foods(removed), kept=kept)
    return {"type": "action", "action": "remove_allergy", "question": question}


def name_foods(allergens: list[str]) -> str:
    return ", ".join(name.replace("_", " ") for name in allergens)


def replace_card(
    dish: dict | None, quantity: int, old_restaurant: str | None, phrases: Phrases
) -> dict:
    name = phrases.get("new_dish")
    if dish:
        portions = f"{quantity} x {dish['name']} ({rupees(dish['price'] * quantity)})"
        name = phrases.get("dish_from", dish=portions, restaurant=dish["restaurant_name"])
    old = old_restaurant or phrases.get("old_restaurant")
    question = phrases.get("ask_replace", old=old, dish=name)
    return {"type": "action", "action": "add_to_cart", "question": question}


def list_items(items: list[dict]) -> str:
    return ", ".join(f"{item['quantity']} x {item['name']}" for item in items)


def list_dishes(dishes: list[dict]) -> str:
    """Enough about each dish to answer 'which of these is the cheapest?'."""
    lines = [
        f"{number}. {dish['name']} ({dish['dish_id']}) from {dish['restaurant_name']}, "
        f"{rupees(dish['price'])}, spice {dish['spice_level']}, {dish['eta_minutes']} minutes, "
        f"rated {dish['rating']}, {dish['veg_type']}, "
        f"contains {name_foods(dish['allergens']) or 'no listed allergens'}"
        for number, dish in enumerate(dishes, start=1)
    ]
    return "; ".join(lines)


def describe_offer(dishes: list[dict]) -> str:
    return "Dishes shown to the user, in this order: " + list_dishes(dishes)


def describe_card(card: dict) -> str:
    """What the model is told about a card, so that 'the second one' works later."""
    if card["type"] == "offer":
        return describe_offer(card["dishes"])
    if card["type"] == "question":
        return f"Choices shown to the user: {', '.join(card['choices'])}"
    if card["type"] == "order":
        order = card["order"]
        items = list_items(order["items"])
        return f"Order {order['order_id']} is {order['status']}: {items}, {rupees(order['total'])}"
    if card["type"] == "preview":
        cart = card["cart"]
        items = list_items(cart["items"])
        return f"Preview shown, not ordered yet: {items} from {cart['restaurant_name']}"
    return f"Asked the user, not done yet: {card['question']}"


def describe_search(arguments: dict) -> str:
    wanted = arguments.get("query") or arguments.get("cuisine") or "dishes"
    text = f"Searching for {wanted}"
    if arguments.get("max_price"):
        text += f" under Rs {arguments['max_price']}"
    if arguments.get("max_eta_minutes"):
        text += f" within {arguments['max_eta_minutes']} minutes"
    return text


STEP_LABELS = {
    "get_menu": "Reading the menu",
    "add_to_cart": "Adding to the cart",
    "update_cart_item": "Changing the cart",
    "view_cart": "Checking the cart",
    "clear_cart": "Clearing the cart",
    "save_limits": "Saving your limits",
    "remove_allergy": "Taking back an allergy",
    "preview_order": "Checking the order",
    "place_order": "Placing the order",
    "track_order": "Checking the order status",
    "cancel_order": "Cancelling the order",
}


def describe_step(name: str, arguments: dict) -> str:
    """A readable line for the tool trace in the chat."""
    if name == "search_restaurants":
        return describe_search(arguments)
    return STEP_LABELS.get(name, name)
