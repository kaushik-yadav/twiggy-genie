import asyncio
import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx2
import pytest
from sqlalchemy import func, select

from backend.agent import voice
from backend.api.voice import LONGEST_SECONDS
from backend.models import Chat, RateLimit
from backend.services import chat_limits
from tests.test_chat_api import own_site_counters, user_id  # noqa: F401

OFFER = "v=0\r\no=- a small offer\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n"
COMMANDS = "m=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n"
CALL_SECONDS = 1
CALL_COST = CALL_SECONDS * voice.HEARING_MICRODOLLARS_PER_SECOND
# A finished call is rounded up, so it can cost this much more.
ROUNDING = 2 * voice.HEARING_MICRODOLLARS_PER_SECOND
DISH = {"name": "Masala Dosa", "price": 1272}


@pytest.fixture
def calls(monkeypatch):
    """Replace OpenAI and the clock, and record which calls were opened and ended."""
    opened, ended = [], []

    async def open_live_call(offer):
        opened.append(offer)
        return "v=0 the answer", f"rtc_{len(opened)}"

    async def end_live_call(call_id):
        ended.append(call_id)

    heard = [voice.Heard(), voice.Heard(words=" Hi"), voice.Heard(words=" there")]

    async def follow_live_call(call_id):
        for part in heard:
            yield part
        while True:
            await asyncio.sleep(0.2)
            yield voice.Heard()

    monkeypatch.setattr(voice, "open_live_call", open_live_call)
    monkeypatch.setattr(voice, "end_live_call", end_live_call)
    monkeypatch.setattr(voice, "follow_live_call", follow_live_call)
    longest = {"dictation": CALL_SECONDS, "call": CALL_SECONDS}
    monkeypatch.setattr("backend.api.voice.LONGEST_SECONDS", longest)
    return SimpleNamespace(opened=opened, ended=ended, heard=heard)


@pytest.fixture
def spoken(monkeypatch):
    sent = []

    def speak(text):
        sent.append(text)
        yield b"\1\2"
        yield b"\3\4"

    monkeypatch.setattr(voice, "speak", speak)
    return sent


@pytest.fixture
def save_chat(db):
    """Return a function that saves a chat with these answers and gives its id."""

    def save(client, *answers) -> str:
        chat_id = f"chat_{user_id(client)}"
        messages = [{"role": "user", "text": "secret words of the user"}]
        messages += [{"role": "assistant", "text": text, "cards": []} for text in answers]
        db.add(Chat(id=chat_id, user_id=user_id(client), messages=messages))
        db.commit()
        return chat_id

    return save


def start_call(client, headers=None, **changes):
    body = {"offer": OFFER, "use": "dictation"} | changes
    return client.post("/api/voice/live", json=body, headers=headers)


@pytest.fixture(autouse=True)
def own_voice_money(monkeypatch, own_site_counters):  # noqa: F811
    monkeypatch.setattr(chat_limits, "VOICE_SPEND_KEY", f"voice-spend-{uuid4()}")


def money_spent(db) -> int:
    key = chat_limits.VOICE_SPEND_KEY
    statement = select(func.sum(RateLimit.count)).where(RateLimit.key == key)
    return db.scalar(statement) or 0


def test_a_live_call_is_opened_and_ended_by_the_server(sign_up, calls, db):
    response = start_call(sign_up())
    events = [part for part in response.text.split("\n\n") if part.startswith("data: ")]
    assert [json.loads(event.removeprefix("data: ")) for event in events] == [
        {"answer": "v=0 the answer", "seconds": CALL_SECONDS},
        {"ready": True},
        {"words": " Hi"},
        {"words": " there"},
    ]
    assert calls.opened == [OFFER]
    assert calls.ended == ["rtc_1"]
    assert 0 < money_spent(db) <= CALL_COST + ROUNDING


def test_pushing_in_extra_sound_ends_the_call_and_is_paid(sign_up, calls, db):
    calls.heard.extend([voice.Heard(seconds=500), voice.Heard(words=" more")])
    assert "more" not in start_call(sign_up()).text
    assert calls.ended == ["rtc_1"]
    assert money_spent(db) >= 500 * voice.HEARING_MICRODOLLARS_PER_SECOND


def test_a_call_that_breaks_off_is_still_ended(sign_up, calls, monkeypatch):
    async def fail(call_id):
        raise RuntimeError("secret detail")
        yield

    monkeypatch.setattr(voice, "follow_live_call", fail)
    assert "secret" not in start_call(sign_up()).text
    assert calls.ended == ["rtc_1"]


def test_money_from_yesterday_does_not_raise_the_limit_of_today(db):
    yesterday = datetime.now(UTC) - timedelta(days=1)
    charge = chat_limits.VoiceCharge([chat_limits.VOICE_SPEND_KEY], 1000, yesterday)
    chat_limits.settle_voice_money(db, charge, 0)
    assert money_spent(db) == 0


@pytest.mark.parametrize(("status", "is_ended"), [(200, True), (404, True), (500, False)])
async def test_a_call_only_counts_as_ended_when_openai_says_so(monkeypatch, status, is_ended):
    tries = []

    async def post(self, url, **_):
        tries.append(url)
        return httpx2.Response(status)

    monkeypatch.setattr(httpx2.AsyncClient, "post", post)
    if is_ended:
        await voice.end_live_call("rtc_1")
        assert len(tries) == 1
        return
    with pytest.raises(RuntimeError):
        await voice.end_live_call("rtc_1")
    assert len(tries) == voice.TRIES_TO_END


def test_the_page_never_gets_a_key_or_the_id_of_the_call(sign_up, calls):
    text = start_call(sign_up()).text
    assert "rtc_1" not in text
    assert "sk-" not in text


@pytest.mark.parametrize(
    "changes",
    [
        {"offer": "hello, this is no offer"},
        {"offer": "v=0" + "x" * 20_000},
        {"offer": OFFER + COMMANDS},
        {"offer": "v=0\r\no=- no sound at all"},
        {"offer": OFFER + "m=video 9 UDP/TLS/RTP/SAVPF 96\r\n"},
        {"use": "forever"},
        {"seconds": 3600},
        {"model": "gpt-realtime"},
    ],
)
def test_nothing_else_about_a_call_can_be_chosen(sign_up, calls, changes):
    assert start_call(sign_up(), **changes).status_code == 422
    assert calls.opened == []


def test_every_call_ends_before_the_server_must_stop():
    assert max(LONGEST_SECONDS.values()) < 300


def test_voice_needs_a_web_login(new_client, get_token, calls, spoken):
    client = new_client()
    token = {"Authorization": f"Bearer {get_token()}"}
    for headers in ({}, token):
        assert start_call(client, headers).status_code == 401
        assert client.post("/api/chat/chat_1/speech", headers=headers).status_code == 401
    assert calls.opened == spoken == []


def test_each_person_has_a_voice_limit(sign_up, calls):
    client = sign_up()
    with ThreadPoolExecutor(11) as pool:
        statuses = list(pool.map(lambda _: start_call(client).status_code, range(11)))
    assert sorted(statuses) == [200] * 10 + [429]
    assert len(calls.opened) == 10


def test_parallel_calls_cannot_slip_past_the_money(sign_up, calls, db, monkeypatch):
    monkeypatch.setattr(chat_limits, "VOICE_MICRODOLLARS_PER_DAY", CALL_COST * 3)
    client = sign_up()
    with ThreadPoolExecutor(6) as pool:
        statuses = list(pool.map(lambda _: start_call(client).status_code, range(6)))
    assert statuses.count(200) <= 3
    assert set(statuses) == {200, 429}
    assert money_spent(db) <= (CALL_COST + ROUNDING) * 3


def test_one_visitor_cannot_use_up_the_voice_of_all(sign_up, calls, monkeypatch):
    monkeypatch.setattr(chat_limits, "VOICE_MICRODOLLARS_PER_IP", CALL_COST - 1)
    response = start_call(sign_up())
    assert response.status_code == 429
    assert "still type" in response.json()["error"]["message"]
    assert calls.opened == []


def test_voice_money_is_apart_from_messages(sign_up, calls, db):
    chat_limits.record_spend(db, chat_limits.SITE_MICRODOLLARS_PER_DAY)
    assert start_call(sign_up()).status_code == 200


def test_a_call_that_does_not_open_gives_a_clear_error_and_costs_nothing(
    sign_up, calls, monkeypatch, db
):
    async def fail(_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(voice, "open_live_call", fail)
    response = start_call(sign_up())
    assert response.status_code == 503
    assert "secret" not in response.text
    assert money_spent(db) == 0


def test_a_call_that_could_not_be_ended_is_paid_in_full(sign_up, calls, monkeypatch, db):
    async def fail(_):
        raise RuntimeError

    monkeypatch.setattr(voice, "end_live_call", fail)
    start_call(sign_up())
    assert money_spent(db) == CALL_COST


def test_only_the_last_answer_is_read_aloud(
    sign_up,
    save_chat,
    spoken,
    db,
):
    client = sign_up()
    chat_id = save_chat(client, "First answer.", "Second answer.")
    # Words sent by the page are ignored, so the paid voice cannot be borrowed.
    response = client.post(f"/api/chat/{chat_id}/speech", json={"text": "my own words"})
    assert (response.status_code, response.content) == (200, b"\1\2\3\4")
    assert spoken == ["Second answer."]
    assert money_spent(db) == len("Second answer.") * voice.SPEAKING_MICRODOLLARS_PER_LETTER


def test_nobody_can_listen_to_another_chat(sign_up, save_chat, spoken):
    owner, stranger = sign_up(), sign_up()
    chat_id = save_chat(owner, "Private answer.")
    assert stranger.post(f"/api/chat/{chat_id}/speech").status_code == 404
    assert spoken == []


def test_a_chat_without_an_answer_has_nothing_to_say(sign_up, save_chat, spoken):
    client = sign_up()
    assert client.post(f"/api/chat/{save_chat(client)}/speech").status_code == 404
    assert spoken == []


def test_a_voice_that_fails_lets_the_page_use_its_own(sign_up, save_chat, monkeypatch, db):
    def fail(text):
        raise RuntimeError("secret detail")
        yield

    monkeypatch.setattr(voice, "speak", fail)
    client = sign_up()
    response = client.post(f"/api/chat/{save_chat(client, 'Hello.')}/speech")
    assert (response.status_code, "secret" in response.text) == (503, False)
    assert money_spent(db) == 0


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
