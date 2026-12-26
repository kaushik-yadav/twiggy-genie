from backend.agent.phrases import Phrases
from backend.services.allergens import untracked_allergens

DISH_FIELDS = (
    "dish_id", "name", "price", "veg_type", "spice_level", "allergens", "eta_minutes", "rating"
)  # fmt: skip
CART_FIELDS = (
    "restaurant_name", "items", "total", "eta_minutes", "applied_diets", "applied_allergens",
    "max_total",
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
        "warnings": preview["warnings"],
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


def offer_card(dishes: list[dict], safety: dict) -> dict:
    return {"type": "offer", "dishes": dishes, "safety": safety}


def describe_named_limits(limits: dict) -> str:
    """For example 'no peanut, only jain food, at most Rs 150'."""
    parts = [f"no {name.replace('_', ' ')}" for name in limits.get("exclude_allergens", [])]
    if "diet" in limits:
        parts.append(f"only {limits['diet']} food")
    if "max_total" in limits:
        parts.append(f"at most {rupees(limits['max_total'])}")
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
