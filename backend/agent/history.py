import re

from backend.agent import cards
from backend.agent.llm import Entry, Message

MESSAGES_FOR_MODEL = 20


def read_history(messages: list[dict]) -> list[Entry]:
    """Earlier messages, with a note about every card the user saw."""
    entries = []
    for message in messages[-MESSAGES_FOR_MODEL:]:
        text = message.get("food_part", message["text"])
        if text:
            entries.append(Message(message["role"], text))
        for card in message.get("cards", []):
            entries.append(Message("note", cards.describe_card(card)))
        if message.get("named"):
            text = f"Dishes you named: {cards.list_dishes(message['named'])}"
            entries.append(Message("note", text))
    return entries


def find_dishes_in_text(text: str, dishes: list[dict]) -> list[dict]:
    """Dishes an answer names in words, so that 'add that' later means the right one."""
    found = []
    # The longest name first, or 'Pani Puri (Special)' would also count as 'Pani Puri'.
    names = sorted({dish["name"] for dish in dishes}, key=len, reverse=True)
    for name in names:
        if name.lower() not in text.lower():
            continue
        same_name = [dish for dish in dishes if dish["name"] == name]
        with_place = [dish for dish in same_name if dish["restaurant_name"] in text]
        found.extend(with_place or same_name)
        text = re.sub(re.escape(name), " ", text, flags=re.IGNORECASE)
    return found[:5]


def history_of_user(messages: list[dict]) -> list[dict]:
    return [entry for entry in messages if entry["role"] == "user"]
