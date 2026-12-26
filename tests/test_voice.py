import asyncio
import base64
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from backend.agent import voice
from backend.agent.phrases import list_clips
from backend.agent.speaker import take_known_start
from backend.api.voice import LONGEST_SECONDS
from backend.models import RateLimit
from backend.services import chat_limits
from tests.test_chat_api import own_site_counters, play  # noqa: F401

CLIP_FOLDER = Path("frontend/src/voice")
SETUP_LIMIT = 90
DICTATION_COST = LONGEST_SECONDS["dictation"] * voice.HEARING_MICRODOLLARS_PER_SECOND
DISH = {"name": "Masala Dosa", "price": 1272}


@pytest.fixture
def tokens(monkeypatch):
    """Replace Google's one-time tokens, and record how long each may be used."""
    made = []

    def create(seconds):
        made.append(seconds)
        return f"auth_tokens/{len(made)}"

    monkeypatch.setattr(voice, "create_hearing_token", create)
    return made


@pytest.fixture
def spoken(monkeypatch):
    sent = []

    async def speak(text):
        sent.append(text)
        yield b"\1\2"
        yield b"\3\4"

    monkeypatch.setattr(voice, "speak", speak)
    return sent


@pytest.fixture(autouse=True)
def own_voice_money(monkeypatch, own_site_counters):  # noqa: F811
    monkeypatch.setattr(chat_limits, "VOICE_SPEND_KEY", f"voice-spend-{uuid4()}")


def listen(client, headers=None, **changes):
    return client.post("/api/voice/live", json={"use": "dictation"} | changes, headers=headers)


def talk(client, message="hi", is_call=True) -> list[dict]:
    response = client.post("/api/chat", json={"message": message, "is_call": is_call})
    assert response.status_code == 200, response.text
    lines = [line for line in response.text.split("\n") if line.startswith("data: ")]
    return [json.loads(line.removeprefix("data: ")) for line in lines]


def pick_sound(events: list[dict]) -> list[dict]:
    return [event for event in events if event["type"] in ("clip", "sound", "spoken")]


def money_spent(db) -> int:
    key = chat_limits.VOICE_SPEND_KEY
    statement = select(func.sum(RateLimit.count)).where(RateLimit.key == key)
    return db.scalar(statement) or 0


@pytest.mark.parametrize("use", ["dictation", "call"])
def test_the_page_gets_one_locked_line_paid_in_full(sign_up, tokens, db, use):
    body = listen(sign_up(), use=use).json()
    seconds = LONGEST_SECONDS[use]
    assert body == {"token": "auth_tokens/1", "setup": voice.HEARING, "seconds": seconds}
    assert tokens == [seconds]
    assert money_spent(db) == seconds * voice.HEARING_MICRODOLLARS_PER_SECOND


def test_a_token_works_once_and_can_only_write_down_speech(monkeypatch):
    sent = []

    def post(url, headers, json, timeout):
        sent.append(json)
        reply = {"name": "auth_tokens/1"}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: reply)

    monkeypatch.setattr(voice.httpx2, "post", post)
    before = datetime.now(UTC)
    assert voice.create_hearing_token(SETUP_LIMIT) == "auth_tokens/1"
    body = sent[0]
    assert body["uses"] == 1
    assert body["bidiGenerateContentSetup"] == voice.HEARING
    assert body["bidiGenerateContentSetup"]["generationConfig"] == {"responseModalities": ["TEXT"]}
    longest = timedelta(seconds=SETUP_LIMIT + voice.SPARE_SECONDS + 5)
    assert datetime.fromisoformat(body["expireTime"]) < before + longest


def test_the_page_never_gets_the_real_key(sign_up, tokens):
    key = voice.get_settings().gemini_api_key
    assert not key or key not in listen(sign_up()).text


@pytest.mark.parametrize(
    "changes",
    [{"use": "forever"}, {"use": None}, {"seconds": 3600}, {"model": "gemini"}, {"setup": {}}],
)
def test_nothing_else_about_a_line_can_be_chosen(sign_up, tokens, changes):
    assert listen(sign_up(), **changes).status_code == 422
    assert tokens == []


def test_voice_needs_a_web_login(new_client, get_token, tokens):
    client = new_client()
    for headers in ({}, {"Authorization": f"Bearer {get_token()}"}):
        assert listen(client, headers).status_code == 401
    assert tokens == []


def test_each_person_has_a_voice_limit(sign_up, tokens):
    client = sign_up()
    with ThreadPoolExecutor(11) as pool:
        statuses = list(pool.map(lambda _: listen(client).status_code, range(11)))
    assert sorted(statuses) == [200] * 10 + [429]
    assert len(tokens) == 10


def test_parallel_lines_cannot_slip_past_the_money(sign_up, tokens, db, monkeypatch):
    monkeypatch.setattr(chat_limits, "VOICE_MICRODOLLARS_PER_DAY", DICTATION_COST * 3)
    client = sign_up()
    with ThreadPoolExecutor(6) as pool:
        statuses = list(pool.map(lambda _: listen(client).status_code, range(6)))
    assert statuses.count(200) <= 3
    assert set(statuses) == {200, 429}
    assert money_spent(db) <= DICTATION_COST * 3


def test_one_visitor_cannot_use_up_the_voice_of_all(sign_up, tokens, monkeypatch):
    monkeypatch.setattr(chat_limits, "VOICE_MICRODOLLARS_PER_IP", DICTATION_COST - 1)
    response = listen(sign_up())
    assert response.status_code == 429
    assert "still type" in response.json()["error"]["message"]
    assert tokens == []


def test_voice_money_is_apart_from_messages(sign_up, tokens, db):
    chat_limits.record_spend(db, chat_limits.SITE_MICRODOLLARS_PER_DAY)
    assert listen(sign_up()).status_code == 200


def test_a_line_that_does_not_open_gives_a_clear_error_and_costs_nothing(sign_up, monkeypatch, db):
    def fail(_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(voice, "create_hearing_token", fail)
    response = listen(sign_up())
    assert response.status_code == 503
    assert "secret" not in response.text
    assert money_spent(db) == 0


def test_money_from_yesterday_does_not_raise_the_limit_of_today(db):
    yesterday = datetime.now(UTC) - timedelta(days=1)
    charge = chat_limits.VoiceCharge([chat_limits.VOICE_SPEND_KEY], 1000, yesterday)
    chat_limits.settle_voice_money(db, charge, 0)
    assert money_spent(db) == 0


def test_a_call_hears_the_answer_in_the_same_stream(sign_up, play, spoken, db):  # noqa: F811
    play("Dosa is a crisp pancake.")
    events = talk(sign_up())
    assert pick_sound(events) == [
        {"type": "sound", "data": base64.b64encode(b"\1\2").decode()},
        {"type": "sound", "data": base64.b64encode(b"\3\4").decode()},
        {"type": "spoken", "is_whole": True},
    ]
    assert "done" in [event["type"] for event in events]
    assert spoken == ["Dosa is a crisp pancake."]
    assert money_spent(db) == len(spoken[0]) * voice.SPEAKING_MICRODOLLARS_PER_LETTER


def test_a_typed_chat_is_never_read_aloud(sign_up, play, spoken, db):  # noqa: F811
    play("Dosa is a crisp pancake.")
    assert pick_sound(talk(sign_up(), is_call=False)) == []
    assert spoken == []
    assert money_spent(db) == 0


def test_the_question_of_an_order_is_always_read(sign_up, play, spoken):  # noqa: F811
    play([("add_to_cart", {"dish_id": "D0001"})], [("preview_order", {"note": "A good pick."})])
    assert pick_sound(talk(sign_up(), "a dosa"))[-1] == {"type": "spoken", "is_whole": True}
    assert "Reply yes" in spoken[-1]


def test_a_voice_that_fails_is_never_called_whole(sign_up, play, monkeypatch):  # noqa: F811
    async def fail(text):
        raise RuntimeError("secret detail")
        yield

    monkeypatch.setattr(voice, "speak", fail)
    play("Dosa is a crisp pancake.")
    events = talk(sign_up())
    assert pick_sound(events) == [{"type": "spoken", "is_whole": False}]
    assert "secret" not in json.dumps(events)
    assert "Dosa is a crisp pancake." in json.dumps(events)


def test_without_voice_money_the_answer_still_comes(sign_up, play, spoken, monkeypatch):  # noqa: F811
    monkeypatch.setattr(chat_limits, "VOICE_MICRODOLLARS_PER_DAY", 1)
    play("Dosa is a crisp pancake.")
    events = talk(sign_up())
    assert pick_sound(events) == [{"type": "spoken", "is_whole": False}]
    assert "Dosa is a crisp pancake." in json.dumps(events)
    assert spoken == []


def test_the_answer_is_saved_before_the_voice_has_finished(sign_up, play, monkeypatch):  # noqa: F811
    async def speak_slowly(text):
        await asyncio.sleep(1.5)
        yield b"\1\2"

    monkeypatch.setattr(voice, "speak", speak_slowly)
    play("Dosa is a crisp pancake.")
    started = time.perf_counter()
    types = [event["type"] for event in talk(sign_up())]
    assert time.perf_counter() - started >= 1.5
    assert types.index("done") < types.index("sound")


def test_fixed_sentences_are_played_from_a_recording():
    sentence, name = next(iter(list_clips().items()))
    assert take_known_start(f"{sentence} Dosa is here.") == ([name], "Dosa is here.")
    # Only the start, because the voice model needs the rest in one piece.
    assert take_known_start(f"Dosa is here. {sentence}") == ([], f"Dosa is here. {sentence}")


def test_every_fixed_sentence_has_a_recording():
    recorded = {path.stem for path in CLIP_FOLDER.glob("*.mp3")}
    assert set(list_clips().values()) <= recorded


@pytest.mark.parametrize(
    ("card", "words"),
    [
        ({"type": "question", "choices": ["Pizza", "Dosa"]}, "Pizza, Dosa."),
        ({"type": "offer", "dishes": [DISH]}, "Number 1: Masala Dosa, Rs 1,272."),
        ({"type": "action", "question": "Reply yes to clear it."}, "Reply yes to clear it."),
        ({"type": "order", "order": {"status": "OUT_FOR_DELIVERY"}}, "It is on the way."),
        (
            {
                "type": "preview",
                "cart": {
                    "restaurant_name": "Dosa Cafe",
                    "eta_minutes": 25,
                    "items": [{"quantity": 2, "name": "Masala Dosa"}],
                },
                "warnings": ["Contains egg."],
                "question": "Reply yes to place this order.",
            },
            "2 Masala Dosa, from Dosa Cafe. It arrives in about 25 minutes. Contains egg. "
            "Reply yes to place this order.",
        ),
    ],
)
def test_the_cards_are_read_out_too(card, words):
    assert voice.read_aloud({"text": "Here.", "cards": [card]}) == f"Here. {words}"


def test_a_long_answer_never_loses_its_question():
    card = {"type": "action", "question": "Reply yes to clear it."}
    spoken = voice.read_aloud({"text": "word " * 500, "cards": [card]})
    assert spoken.endswith("Reply yes to clear it.")
    assert len(spoken) <= voice.LONGEST_SPEECH + 1


def test_only_sound_is_taken_from_the_stream():
    sound = {"delta": {"type": "audio", "data": base64.b64encode(b"\1\2").decode()}}
    assert voice.read_sound(f"data: {json.dumps(sound)}") == b"\1\2"
    for line in ("", "event: step.delta", "data: [DONE]", 'data: {"delta": {"type": "text"}}'):
        assert voice.read_sound(line) == b""


def test_a_card_in_hindi_letters_is_read_in_hindi():
    cart = {"restaurant_name": "Dosa Cafe", "eta_minutes": 25, "items": []}
    question = "टोटल Rs 200 है। ऑर्डर करने के लिए हाँ बोलिए।"
    card = {"type": "preview", "cart": cart, "warnings": [], "question": question}
    assert "25 मिनट" in voice.read_aloud({"text": "", "cards": [card]})
