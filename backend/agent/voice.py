import base64
import json
import re
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import httpx2

from backend.agent.cards import rupees
from backend.agent.llm import TIMEOUT_SECONDS
from backend.agent.menu_words import list_dish_names
from backend.agent.phrases import Phrases, find_language
from backend.config import get_settings

HEARING_MODEL = "models/gemini-transcribe-live-1"
TOKENS_URL = "https://generativelanguage.googleapis.com/v1beta/auth_tokens"
# The page connects within this time, and sound may arrive a little late at the end.
SECONDS_TO_CONNECT = 60
SPARE_SECONDS = 10
SPEAKING_MODEL = "gemini-3.8-flash-tts"
SPEAKING_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
KEEP_OPEN_SECONDS = 240
VOICE = "Sulafat"
VOICE_STYLE = "warm, clear Indian English, brisk natural conversation pace"
SPOKEN_WORDS = [
    "Genie", "options", "order", "cart", "add", "cancel", "budget", "allergy", "spicy", "sweet",
    "South Indian", "North Indian", "rupees", "under", "idli sambhar", "veg", "nonveg", "Jain",
    "vegan", "gluten", "dairy", "peanut",
]  # fmt: skip
# Google keeps to this for the whole connection, whatever the page asks for.
HEARING = {
    "model": HEARING_MODEL,
    "generationConfig": {"responseModalities": ["TEXT"]},
    "inputAudioTranscription": {
        "languageCodes": ["hi-IN", "en-IN"],
        "customVocabulary": [*list_dish_names(), *SPOKEN_WORDS],
    },
}

# $0.0064 a minute, rounded up.
HEARING_MICRODOLLARS_PER_SECOND = 107
# About 2 audio tokens per letter, at the price from January 2027.
SPEAKING_MICRODOLLARS_PER_LETTER = 36
LONGEST_SPEECH = 700

STATUS_WORDS = {
    "PLACED": "placed",
    "ACCEPTED": "accepted",
    "PREPARING": "being cooked",
    "OUT_FOR_DELIVERY": "on the way",
    "DELIVERED": "delivered",
    "CANCELLED": "cancelled",
}


def google_headers() -> dict[str, str]:
    return {"x-goog-api-key": get_settings().gemini_api_key}


def create_hearing_token(seconds: int) -> str:
    """Lets a page open one connection that can only write down speech, for this long."""
    now = datetime.now(UTC)
    body = {
        "uses": 1,
        "newSessionExpireTime": (now + timedelta(seconds=SECONDS_TO_CONNECT)).isoformat(),
        "expireTime": (now + timedelta(seconds=seconds + SPARE_SECONDS)).isoformat(),
        "bidiGenerateContentSetup": HEARING,
    }
    response = httpx2.post(TOKENS_URL, headers=google_headers(), json=body, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()["name"]


def describe_card_aloud(card: dict) -> str:
    """What a listener must hear, because they may not be looking at the screen."""
    if card["type"] == "question":
        return ", ".join(card["choices"]) + "."
    if card["type"] == "offer":
        dishes = enumerate(card["dishes"], start=1)
        return " ".join(
            f"Number {number}: {dish['name']}, {rupees(dish['price'])}." for number, dish in dishes
        )
    if card["type"] == "preview":
        cart = card["cart"]
        items = ", ".join(f"{item['quantity']} {item['name']}" for item in cart["items"])
        warnings = " ".join(card["warnings"])
        question = card["question"]
        script = "hindi" if re.search(r"[\u0900-\u097f]", question) else "hinglish"
        phrases = Phrases(find_language([question], script))
        arrival = phrases.get("arrives_in", minutes=cart["eta_minutes"])
        order = f"{items}, from {cart['restaurant_name']}. {arrival}"
        return f"{order} {warnings} {card['question']}"
    if card["type"] == "action":
        return card["question"]
    status = card["order"]["status"]
    # A new or cancelled order is already named in the answer above it.
    return "" if status in ("PLACED", "CANCELLED") else f"It is {STATUS_WORDS[status]}."


def read_aloud(answer: dict) -> str:
    """One saved answer as speech, with what its cards show."""
    shown = " ".join(map(describe_card_aloud, answer["cards"]))
    # Only the text is cut, because the cards hold the warnings and the question.
    text = answer["text"][: max(0, LONGEST_SPEECH - len(shown))]
    return " ".join(f"{text} {shown}".split())


@lru_cache
def speaking_client() -> httpx2.AsyncClient:
    """Kept open between answers, because a new connection delays the first sound."""
    limits = httpx2.Limits(keepalive_expiry=KEEP_OPEN_SECONDS)
    return httpx2.AsyncClient(timeout=TIMEOUT_SECONDS, limits=limits)


async def speak(text: str) -> AsyncIterator[bytes]:
    """Stream the text as 24 kHz, 16-bit, mono sound while it is being made."""
    spoken = {
        "type": "text",
        "text": text,
        # Kept apart from the text, or the voice would read the style aloud too.
        "annotations": [{"type": "speech_metadata", "style": VOICE_STYLE}],
    }
    body = {
        "model": SPEAKING_MODEL,
        "input": [{"type": "user_input", "content": [spoken]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": VOICE}]},
        "stream": True,
        "store": False,
    }
    request = speaking_client().stream("POST", SPEAKING_URL, headers=google_headers(), json=body)
    async with request as response:
        response.raise_for_status()
        async for line in response.aiter_lines():
            sound = read_sound(line)
            if sound:
                yield sound


def read_sound(line: str) -> bytes:
    """The sound in one server-sent event. Other events carry none."""
    if not line.startswith("data: {"):
        return b""
    delta = json.loads(line.removeprefix("data: ")).get("delta") or {}
    return base64.b64decode(delta["data"]) if delta.get("type") == "audio" else b""
