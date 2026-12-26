import asyncio
import base64
import json
import re
import time
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

import httpx2
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from backend.agent.cards import rupees
from backend.agent.llm import TIMEOUT_SECONDS
from backend.agent.menu_words import list_dish_names
from backend.agent.phrases import Phrases, find_language
from backend.config import get_settings

HEARING_MODEL = "gpt-live-transcribe"
CALLS_URL = "https://api.openai.com/v1/realtime/calls"
EVENTS_URL = "wss://api.openai.com/v1/realtime"
TRIES_TO_END = 3
# Also in a sentence without a pause, so that OpenAI keeps telling how long it was.
LONGEST_PART_SECONDS = 30
HEARD = "conversation.item.input_audio_transcription"
SPEAKING_MODEL = "gemini-3.8-flash-tts"
SPEAKING_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
VOICE = "Sulafat"
VOICE_STYLE = "warm, clear Indian English, brisk natural conversation pace"
RECORDING = (
    "A customer in India talks to a food delivery app in Hinglish: Hindi mixed with English words. "
    "Write it as people type it in chat, with English words in English spelling. For example: "
    "'Mujhe kuch spicy chahiye, 300 rupees ke under. Aur kya options hain?'"
)
SPOKEN_WORDS = [
    "Genie", "options", "order", "cart", "add", "cancel", "budget", "allergy", "spicy", "sweet",
    "South Indian", "North Indian", "rupees", "under", "idli sambhar", "veg", "nonveg", "Jain",
    "vegan", "gluten", "dairy", "peanut",
]  # fmt: skip
HEARING = {
    "type": "transcription",
    "audio": {
        "input": {
            "transcription": {
                "model": HEARING_MODEL,
                "languages": ["en", "hi"],
                "prompt": RECORDING,
                "keywords": [*list_dish_names(), *SPOKEN_WORDS],
            },
            "noise_reduction": {"type": "near_field"},
        }
    },
}

# $0.017 a minute, rounded up.
HEARING_MICRODOLLARS_PER_SECOND = 284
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


def openai_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {get_settings().openai_api_key}"}


async def open_live_call(offer: str) -> tuple[str, str]:
    """Connect a browser's microphone to live transcription. The browser never gets a key."""
    parts = {
        "sdp": (None, offer, "application/sdp"),
        "session": (None, json.dumps(HEARING), "application/json"),
    }
    async with httpx2.AsyncClient(timeout=TIMEOUT_SECONDS) as http:
        response = await http.post(CALLS_URL, headers=openai_headers(), files=parts)
    response.raise_for_status()
    call_id = response.headers["location"].rsplit("/", 1)[-1]
    return response.text, call_id


@dataclass
class Heard:
    """New words, or the seconds OpenAI counted for a finished part of the call."""

    words: str = ""
    seconds: int = 0


async def follow_live_call(call_id: str) -> AsyncIterator[Heard]:
    """What OpenAI hears, at least once a second. The browser itself can only send sound."""
    url = f"{EVENTS_URL}?call_id={call_id}"
    async with connect(url, additional_headers=openai_headers()) as line:
        yield Heard()
        has_words = False
        part_started = time.monotonic()
        while True:
            event = {"type": "quiet"}
            try:
                event = json.loads(await asyncio.wait_for(line.recv(), 1))
            except TimeoutError:
                yield Heard()
            except ConnectionClosed:
                return
            is_long = time.monotonic() - part_started > LONGEST_PART_SECONDS
            if has_words and (event["type"] == "quiet" or is_long):
                # Ends this part, and OpenAI says how long it was.
                await line.send(json.dumps({"type": "input_audio_buffer.commit"}))
                has_words = False
                part_started = time.monotonic()
            if event["type"] == f"{HEARD}.delta":
                has_words = True
                yield Heard(words=event.get("delta") or "")
            if event["type"] == f"{HEARD}.completed":
                yield Heard(seconds=round((event.get("usage") or {}).get("seconds") or 0))


async def end_live_call(call_id: str) -> None:
    """Fails when the call may still be running, so that its money is not given back."""
    async with httpx2.AsyncClient(timeout=TIMEOUT_SECONDS) as http:
        for _ in range(TRIES_TO_END):
            try:
                url = f"{CALLS_URL}/{call_id}/hangup"
                response = await http.post(url, headers=openai_headers())
            except httpx2.HTTPError:
                continue
            # OpenAI answers 404 when the call is already over.
            if response.is_success or response.status_code == 404:
                return
    raise RuntimeError("The live call may still be running")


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


def speak(text: str) -> Iterator[bytes]:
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
    headers = {"x-goog-api-key": get_settings().gemini_api_key}
    request = httpx2.stream(
        "POST", SPEAKING_URL, headers=headers, json=body, timeout=TIMEOUT_SECONDS
    )
    with request as response:
        response.raise_for_status()
        for line in response.iter_lines():
            sound = read_sound(line)
            if sound:
                yield sound


def read_sound(line: str) -> bytes:
    """The sound in one server-sent event. Other events carry none."""
    if not line.startswith("data: {"):
        return b""
    delta = json.loads(line.removeprefix("data: ")).get("delta") or {}
    return base64.b64decode(delta["data"]) if delta.get("type") == "audio" else b""
