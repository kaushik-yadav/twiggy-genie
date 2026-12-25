import base64
import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from backend.agent import voice
from backend.models import Chat, RateLimit
from backend.services import chat_limits
from tests.test_chat_api import own_site_counters, user_id  # noqa: F401

WEBM = {"content-type": "audio/webm;codecs=opus"}
DISH = {"name": "Masala Dosa", "price": 1272}


@pytest.fixture
def heard(monkeypatch):
    """Replace the paid model, and record what it was sent."""
    sent = []

    def write_down(audio, audio_type):
        sent.append((audio, audio_type))
        return "one masala dosa", 300

    monkeypatch.setattr(voice, "write_down", write_down)
    return sent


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


def send_recording(client, audio=b"sound", headers=WEBM):
    return client.post("/api/voice", content=audio, headers=headers)


@pytest.fixture(autouse=True)
def own_voice_money(monkeypatch, own_site_counters):  # noqa: F811
    monkeypatch.setattr(chat_limits, "VOICE_SPEND_KEY", f"voice-spend-{uuid4()}")


def money_spent(db) -> int:
    key = chat_limits.VOICE_SPEND_KEY
    statement = select(func.sum(RateLimit.count)).where(RateLimit.key == key)
    return db.scalar(statement) or 0


def test_a_recording_becomes_text(sign_up, heard, db):
    response = send_recording(sign_up())
    assert response.json() == {"text": "one masala dosa"}
    assert heard == [(b"sound", "audio/webm")]
    assert money_spent(db) == 300


@pytest.mark.parametrize(
    ("audio", "headers", "status"),
    [
        (b"", WEBM, 422),
        (b"sound", {"content-type": "text/html"}, 422),
        (b"{}", {"content-type": "application/json"}, 422),
        (b"x" * 700_001, WEBM, 413),
    ],
)
def test_other_uploads_never_reach_the_model(sign_up, heard, audio, headers, status):
    assert send_recording(sign_up(), audio, headers).status_code == status
    assert heard == []


def test_voice_needs_a_web_login(new_client, get_token, heard, spoken):
    client = new_client()
    token = {"Authorization": f"Bearer {get_token()}"}
    for headers in ({}, token):
        assert send_recording(client, headers=WEBM | headers).status_code == 401
        assert client.post("/api/chat/chat_1/speech", headers=headers).status_code == 401
    assert heard == spoken == []


def test_each_person_has_a_voice_limit(sign_up, heard):
    client = sign_up()
    statuses = [send_recording(client).status_code for _ in range(11)]
    assert statuses == [200] * 10 + [429]
    assert len(heard) == 10


def test_parallel_recordings_cannot_slip_past_the_money(sign_up, heard, db, monkeypatch):
    cost = voice.highest_hearing_cost(b"sound")
    monkeypatch.setattr(chat_limits, "VOICE_MICRODOLLARS_PER_DAY", cost * 3)
    # The money stays reserved while the model listens.
    monkeypatch.setattr(voice, "write_down", lambda *_: ("dosa", cost))
    client = sign_up()
    with ThreadPoolExecutor(6) as pool:
        statuses = list(pool.map(lambda _: send_recording(client).status_code, range(6)))
    assert statuses.count(200) <= 3
    assert set(statuses) == {200, 429}
    assert money_spent(db) <= cost * 3


def test_one_visitor_cannot_use_up_the_voice_of_all(sign_up, heard, monkeypatch):
    monkeypatch.setattr(voice, "write_down", lambda *_: ("", 300_000))
    client = sign_up()
    assert send_recording(client).status_code == 200
    response = send_recording(client)
    assert response.status_code == 429
    assert "still type" in response.json()["error"]["message"]
    assert send_recording(sign_up()).status_code == 200


def test_voice_money_is_apart_from_messages(sign_up, heard, db, monkeypatch):
    chat_limits.record_spend(db, chat_limits.SITE_MICRODOLLARS_PER_DAY)
    assert send_recording(sign_up()).status_code == 200


def test_a_long_transcript_still_fits_in_a_message(sign_up, monkeypatch):
    monkeypatch.setattr(voice, "write_down", lambda *_: ("a" * 900, 300))
    assert len(send_recording(sign_up()).json()["text"]) == 500


def test_a_broken_model_gives_a_clear_error_and_costs_nothing(sign_up, monkeypatch, db):
    def fail(*_):
        raise RuntimeError("secret detail")
        yield

    monkeypatch.setattr(voice, "write_down", lambda *_: next(fail()))
    response = send_recording(sign_up())
    assert response.status_code == 503
    assert "secret" not in response.text
    assert money_spent(db) == 0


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


def test_what_the_hearing_model_is_sent(monkeypatch):
    calls = []

    def create(**call):
        calls.append(call)
        return SimpleNamespace(text=" haan ", usage=SimpleNamespace(seconds=1.6))

    transcriptions = SimpleNamespace(create=create)
    client = SimpleNamespace(audio=SimpleNamespace(transcriptions=transcriptions))
    monkeypatch.setattr(voice, "hearing_client", lambda: client)
    assert voice.write_down(b"sound", "audio/mp4") == ("haan", 120)
    assert calls[0]["file"] == ("speech.mp4", b"sound", "audio/mp4")


def test_hindi_in_gujarati_letters_becomes_hindi():
    assert voice.use_known_script("મુઝે પનીર ચાહિએ, 2 biryani") == "मुझे पनीर चाहिए, 2 biryani"
