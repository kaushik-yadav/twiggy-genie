from backend.agent.phrases import Phrases

DISH_FIELDS = (
    "dish_id", "name", "price", "veg_type", "spice_level", "allergens", "eta_minutes", "rating"
)  # fmt: skip
CART_FIELDS = (
    "restaurant_name", "items", "total", "eta_minutes", "applied_diets", "applied_allergens",
    "max_total",
)  # fmt: skip


def rupees(amount: int) -> str:
    return f"Rs {amount:,}"


def preview_card(preview: dict, phrases: Phrases) -> dict:
    """The order as the server sees it. The confirmation id is left out on purpose."""
    cart = {name: preview["cart"][name] for name in CART_FIELDS}
    question = phrases.get("ask_order", total=rupees(cart["total"]))
    return {
        "type": "preview",
        "cart": cart,
        "delivery_address": preview["delivery_address"],
        "warnings": preview["warnings"],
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


def offer_card(dishes: list[dict]) -> dict:
    return {"type": "offer", "dishes": dishes}


def question_card(choices: list[str]) -> dict:
    return {"type": "question", "choices": choices}


def order_card(order: dict) -> dict:
    return {"type": "order", "order": order}


def cancel_card(order: dict, phrases: Phrases) -> dict:
    total = rupees(order["total"])
    question = phrases.get("ask_cancel", total=total, restaurant=order["restaurant_name"])
    return {"type": "action", "action": "cancel_order", "question": question}


def clear_card() -> dict:
    """Say what happens to the allergies, because losing one is dangerous."""
    question = "This empties your cart and forgets the diet and price limit named in this chat. "
    question += "Your allergies stay on. Reply yes to clear it."
    return {"type": "action", "action": "clear_cart", "question": question}


def remove_allergy_card(removed: list[str], still_avoided: list[str], phrases: Phrases) -> dict:
    kept = phrases.get("still_avoided", foods=name_foods(still_avoided)) if still_avoided else ""
    question = phrases.get("ask_remove_allergy", foods=name_foods(removed), kept=kept)
    return {"type": "action", "action": "remove_allergy", "question": question}


def name_foods(allergens: list[str]) -> str:
    return ", ".join(name.replace("_", " ") for name in allergens)


def replace_card(dish: dict | None, quantity: int) -> dict:
    name = "This dish"
    if dish:
        price = rupees(dish["price"] * quantity)
        name = f"{quantity} x {dish['name']} ({price}) from {dish['restaurant_name']}"
    question = f"{name} is from another restaurant, and one order can only have one. "
    question += "Reply yes to replace the dishes in your cart."
    return {"type": "action", "action": "add_to_cart", "question": question}


def list_items(items: list[dict]) -> str:
    return ", ".join(f"{item['quantity']} x {item['name']}" for item in items)


def describe_offer(dishes: list[dict]) -> str:
    lines = [
        f"{number}. {dish['name']} ({dish['dish_id']}) from {dish['restaurant_name']}, "
        f"{rupees(dish['price'])}, spice {dish['spice_level']}"
        for number, dish in enumerate(dishes, start=1)
    ]
    return "Dishes shown to the user, in this order: " + "; ".join(lines)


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
