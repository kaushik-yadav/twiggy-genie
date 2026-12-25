import base64
import json
from collections.abc import Iterator
from functools import lru_cache

import httpx2
from openai import OpenAI

from backend.agent.cards import rupees
from backend.agent.llm import TIMEOUT_SECONDS
from backend.config import get_settings

HEARING_MODEL = "gpt-transcribe"
SPEAKING_MODEL = "gemini-3.8-flash-tts"
SPEAKING_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
VOICE = "Sulafat"
VOICE_STYLE = "warm, clear Indian English customer assistant, steady pace"
RECORDING = "A customer in India orders food by voice, in English, Hindi or Hinglish."
AUDIO_TYPES = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg", "audio/wav": "wav"}

# $0.0045 a minute.
HEARING_MICRODOLLARS_PER_SECOND = 75
# About 2 audio tokens per letter, at the price from January 2027.
SPEAKING_MICRODOLLARS_PER_LETTER = 36
LONGEST_SPEECH = 700
# The page records in 32 kbit/s. This is far less, so the length is guessed too long, not too short.
FEWEST_BYTES_PER_SECOND = 750

STATUS_WORDS = {
    "PLACED": "placed",
    "ACCEPTED": "accepted",
    "PREPARING": "being cooked",
    "OUT_FOR_DELIVERY": "on the way",
    "DELIVERED": "delivered",
    "CANCELLED": "cancelled",
}


@lru_cache
def hearing_client() -> OpenAI:
    key = get_settings().openai_api_key
    return OpenAI(api_key=key, timeout=TIMEOUT_SECONDS, max_retries=1)


def highest_hearing_cost(audio: bytes) -> int:
    seconds = 1 + len(audio) // FEWEST_BYTES_PER_SECOND
    return seconds * HEARING_MICRODOLLARS_PER_SECOND


def write_down(audio: bytes, audio_type: str) -> tuple[str, int]:
    """Turn a recording into text. Also returns what it cost."""
    heard = hearing_client().audio.transcriptions.create(
        model=HEARING_MODEL,
        file=(f"speech.{AUDIO_TYPES[audio_type]}", audio, audio_type),
        prompt=RECORDING,
        extra_body={"languages": ["en", "hi"]},
    )
    return heard.text.strip(), round(heard.usage.seconds * HEARING_MICRODOLLARS_PER_SECOND)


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
        return f"{items}, from {cart['restaurant_name']}. {warnings} {card['question']}"
    if card["type"] == "action":
        return card["question"]
    return f"It is {STATUS_WORDS[card['order']['status']]}."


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
