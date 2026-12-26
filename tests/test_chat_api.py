import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update

from backend.agent.loop import GenieTurn
from backend.api.dependencies import group_ip
from backend.config import get_settings
from backend.database import engine
from backend.models import AccessToken, Chat, User, utc_now
from backend.services import chat_limits, chats
from backend.services.chats import TURN_LIFETIME
from backend.services.rate_limit import RateLimit, count_attempt
from tests.genie_helpers import ScriptedModel, keep_everything

ADD_DOSA = ("add_to_cart", {"dish_id": "D0001"})
PREVIEW = ("preview_order", {"note": "A good pick."})


@pytest.fixture
def play(monkeypatch):
    """Return a function that scripts the model behind the real endpoint."""

    def script(*replies) -> ScriptedModel:
        model = ScriptedModel(*replies)
        turn = partial(GenieTurn, ask=model, find_food=keep_everything)
        monkeypatch.setattr("backend.api.chat.GenieTurn", turn)
        return model

    return script


@pytest.fixture
def own_site_counters(monkeypatch, still_clock):
    """Give this test its own site-wide counters and one unmoving clock."""
    name = uuid4()
    monkeypatch.setattr(chat_limits, "SPEND_KEY", f"spend-{name}")
    make_limit = chat_limits.Limit

    def rename(key, count, window_seconds):
        is_shared = key in ("genie-site", "genie-demo", "genie-judge")
        return make_limit(f"{key}-{name}" if is_shared else key, count, window_seconds)

    monkeypatch.setattr(chat_limits, "Limit", rename)


def send(client, message, chat_id=None, ask_id=None) -> list[dict]:
    body = {"message": message, "chat_id": chat_id, "ask_id": ask_id}
    response = client.post("/api/chat", json=body)
    assert response.status_code == 200, response.text
    lines = [line for line in response.text.split("\n") if line.startswith("data: ")]
    return [json.loads(line.removeprefix("data: ")) for line in lines]


def find_ask_id(events: list[dict]) -> str:
    return next(event["card"]["ask_id"] for event in events if event["type"] == "card")


def user_id(client) -> str:
    return client.get("/api/me").json()["id"]


def test_ordering_through_the_endpoint(sign_up, play):
    client = sign_up()
    play([ADD_DOSA], [PREVIEW])
    events = send(client, "a dosa")
    types = [event["type"] for event in events]
    assert types[0] == "chat"
    assert types[-1] == "done"
    assert {"step_start", "step_end", "cart", "text", "card"} <= set(types)
    assert "conf_" not in json.dumps(events)
    assert client.get("/api/orders").json() == []

    chat_id = events[0]["chat_id"]
    events = send(client, "yes", chat_id, find_ask_id(events))
    assert [event["card"]["type"] for event in events if event["type"] == "card"] == ["order"]
    assert len(client.get("/api/orders").json()) == 1

    saved = client.get(f"/api/chat/{chat_id}")
    assert [message["role"] for message in saved.json()["messages"]] == [
        "user", "assistant", "user", "assistant",
    ]  # fmt: skip
    assert "conf_" not in saved.text
    assert saved.json()["is_answering"] is False


def test_a_yes_from_an_old_tab_does_not_order_a_newer_cart(sign_up, play):
    client = sign_up()
    play([ADD_DOSA], [PREVIEW])
    first = send(client, "a dosa")
    chat_id = first[0]["chat_id"]
    play([("update_cart_item", {"dish_id": "D0001", "quantity": 2})], [PREVIEW])
    second = send(client, "one more", chat_id, find_ask_id(first))
    for old_id in (find_ask_id(first), None):
        play([PREVIEW])
        second = send(client, "yes", chat_id, old_id)
        assert client.get("/api/orders").json() == []
    send(client, "yes", chat_id, find_ask_id(second))
    assert client.get("/api/orders").json()[0]["items"][0]["quantity"] == 2


def test_genie_uses_its_tools_without_a_token(sign_up, play, db):
    client = sign_up()
    play("Hello")
    send(client, "hi")
    kinds = db.scalars(select(AccessToken.kind).where(AccessToken.user_id == user_id(client)))
    assert list(kinds) == ["session"]


def test_two_turns_at_once_never_mix_their_users(sign_up, play):
    clients = [sign_up() for _ in range(4)]
    play()

    class AddOneDosa(ScriptedModel):
        async def __call__(self, request):
            has_added = any("D0001" in str(vars(entry)) for entry in request.entries)
            self.replies = ["Added."] if has_added else [[ADD_DOSA]]
            async for part in super().__call__(request):
                yield part

    model = AddOneDosa()
    with pytest.MonkeyPatch.context() as patch:
        turn = partial(GenieTurn, ask=model, find_food=keep_everything)
        patch.setattr("backend.api.chat.GenieTurn", turn)
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda client: send(client, "a dosa"), clients))
    for client in clients:
        items = client.get("/api/cart").json()["items"]
        assert [(item["dish_id"], item["quantity"]) for item in items] == [("D0001", 1)]


def test_a_chat_belongs_to_one_user(sign_up, play):
    owner, stranger = sign_up(), sign_up()
    play("Hello")
    chat_id = send(owner, "hi")[0]["chat_id"]
    assert stranger.get(f"/api/chat/{chat_id}").status_code == 404
    response = stranger.post("/api/chat", json={"message": "yes", "chat_id": chat_id})
    assert response.status_code == 404


def test_only_a_web_login_can_chat(new_client, get_token):
    client = new_client()
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
    headers = {"Authorization": f"Bearer {get_token()}"}
    response = client.post("/api/chat", json={"message": "hi"}, headers=headers)
    assert response.status_code == 401


@pytest.mark.parametrize("message", ["", "   ", "x" * 501, None, 5, "a\u0000b"])
def test_bad_messages_are_refused_before_they_count(sign_up, db, message):
    client = sign_up()
    assert client.post("/api/chat", json={"message": message}).status_code == 422
    key = f"genie-user:{user_id(client)}:60"
    assert db.scalar(select(RateLimit.count).where(RateLimit.key == key)) is None


def test_a_second_message_waits_for_the_first(sign_up, play, db):
    client = sign_up()
    play("Hello")
    chat_id = send(client, "hi")[0]["chat_id"]
    busy = update(Chat).where(Chat.id == chat_id)
    db.execute(busy.values(busy_until=utc_now() + TURN_LIFETIME))
    db.commit()
    response = client.post("/api/chat", json={"message": "yes", "chat_id": chat_id})
    assert response.json()["error"]["code"] == "CHAT_BUSY"
    db.execute(busy.values(busy_until=utc_now()))
    db.commit()
    play("Back again")
    send(client, "hi", chat_id)


@asynccontextmanager
async def broken_tools(user_id: str):
    raise ConnectionError("secret detail")
    yield


def test_a_broken_connection_frees_the_chat(sign_up, play, monkeypatch):
    client = sign_up()
    play()
    monkeypatch.setattr("backend.api.chat.connect_own_tools", broken_tools)
    events = send(client, "hi")
    assert [event["type"] for event in events] == ["chat", "error", "done"]
    assert client.get(f"/api/chat/{events[0]['chat_id']}").json()["is_answering"] is False


def test_a_message_that_was_not_answered_ends_the_wait_for_a_yes(sign_up, play, monkeypatch, db):
    client = sign_up()
    play([ADD_DOSA], [PREVIEW])
    chat_id = send(client, "a dosa")[0]["chat_id"]
    pending = db.scalar(select(Chat.pending).where(Chat.id == chat_id))
    monkeypatch.setattr("backend.api.chat.connect_own_tools", broken_tools)
    send(client, "wait, make it two", chat_id)
    db.commit()
    assert db.scalar(select(Chat.pending).where(Chat.id == chat_id)) is None

    db.execute(update(Chat).where(Chat.id == chat_id).values(pending=pending))
    db.commit()
    monkeypatch.setitem(chat_limits.PER_PERSON, chat_limits.MINUTE, 0)
    body = {"message": "wait, make it two", "chat_id": chat_id}
    assert client.post("/api/chat", json=body).status_code == 429
    db.commit()
    assert db.scalar(select(Chat.pending).where(Chat.id == chat_id)) is None


def test_a_turn_holds_no_database_connection(sign_up, play, monkeypatch):
    held = []
    original = ScriptedModel.__call__

    async def watched(self, request):
        held.append(engine.pool.checkedout())
        async for part in original(self, request):
            yield part

    monkeypatch.setattr(ScriptedModel, "__call__", watched)
    play("Hello")
    send(sign_up(), "hi")
    assert held == [0]


def test_an_idle_connection_that_was_closed_is_replaced():
    with engine.connect() as connection:
        connection.connection.record_info["used_at"] = 0
        connection.connection.dbapi_connection.close()
    for _ in range(engine.pool.checkedin()):
        with engine.connect() as connection:
            assert connection.scalar(select(1)) == 1


def test_characters_the_database_cannot_store_are_dropped(sign_up, play, db, own_site_counters):
    client = sign_up()
    question = ("ask_user", {"question": "Dosa\x00 or idli?", "choices": ["Dosa\ud800", "Idli"]})
    play([("search_restaurants", {"query": "dosa\x00"})], [question])
    events = send(client, "hi")
    assert events[-1]["type"] == "done"
    saved = client.get(f"/api/chat/{events[0]['chat_id']}").json()
    assert saved["is_answering"] is False
    assert saved["messages"][-1]["text"] == "Dosa or idli?"
    assert saved["messages"][-1]["cards"][0]["choices"] == ["Dosa", "Idli"]


def test_the_cost_is_saved_even_when_the_chat_cannot_be(sign_up, play, monkeypatch):
    spent = []
    monkeypatch.setattr(chat_limits, "record_spend", lambda db, amount: spent.append(amount))

    def crash(db, chat):
        assert spent == [0]
        raise RuntimeError("the chat could not be saved")

    monkeypatch.setattr("backend.services.chats.finish_turn", crash)
    client = sign_up()
    play("Hello")
    assert send(client, "hi")[-1]["type"] == "done"
    assert spent == [0]


def test_a_wrong_chat_id_uses_up_nothing(sign_up, db):
    client = sign_up()
    body = {"message": "hi", "chat_id": "nope"}
    assert [client.post("/api/chat", json=body).status_code for _ in range(7)] == [404] * 7


PER_MINUTE = chat_limits.PER_PERSON[chat_limits.MINUTE]
PER_MINUTE_AND_IP = chat_limits.PER_IP[chat_limits.MINUTE]


def count(db, person: str, ip: str, email: str = "someone@example.com") -> None:
    chat_limits.count_message(db, User(id=person, email=email), ip)


def is_refused(db, person: str, ip: str, email: str = "someone@example.com") -> bool:
    try:
        count(db, person, ip, email)
    except chat_limits.TwiggyError as error:
        assert error.status == 429
        assert error.details["retry_after_seconds"] >= 1 if error.details else True
        return True
    return False


def test_one_person_is_limited_even_when_the_ip_changes(db, own_site_counters):
    person = str(uuid4())
    results = [is_refused(db, person, f"ip-{uuid4()}") for _ in range(PER_MINUTE + 1)]
    assert results == [False] * PER_MINUTE + [True]


def test_one_ip_is_limited_across_accounts(db, own_site_counters):
    ip = f"ip-{uuid4()}"
    results = [is_refused(db, str(uuid4()), ip) for _ in range(PER_MINUTE_AND_IP + 1)]
    assert results == [False] * PER_MINUTE_AND_IP + [True]


def test_parallel_messages_cannot_slip_past_a_limit(own_site_counters):
    from backend.database import SessionLocal

    person = str(uuid4())

    def attempt(_) -> bool:
        with SessionLocal() as db:
            return is_refused(db, person, f"ip-{uuid4()}")

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(attempt, range(2 * PER_MINUTE)))
    assert results.count(False) == PER_MINUTE


def test_headers_from_the_browser_change_nothing(sign_up, play, own_site_counters):
    """Vercel sets x-real-ip itself. Every other header is ignored."""
    client = sign_up()
    statuses = []
    for number in range(PER_MINUTE + 1):
        play("Hello")
        headers = {
            "x-forwarded-for": f"10.0.0.{number}",
            "cf-connecting-ip": f"10.0.1.{number}",
            "forwarded": f"for=10.0.2.{number}",
            "user-agent": f"browser-{number}",
        }
        response = client.post("/api/chat", json={"message": "hi"}, headers=headers)
        statuses.append(response.status_code)
    assert statuses == [200] * PER_MINUTE + [429]


def test_ipv6_addresses_of_one_connection_count_as_one():
    assert group_ip("2001:db8:1:2::1") == group_ip("2001:db8:1:2:ffff::9") == "2001:db8:1:2::/64"
    assert group_ip("2001:db8:1:3::1") != group_ip("2001:db8:1:2::1")
    assert group_ip("::ffff:1.2.3.4") == group_ip("1.2.3.4") == "1.2.3.4"


def test_demo_visitors_do_not_block_each_other(db, own_site_counters):
    demo = "demo.veg@example.com"
    first, second = f"ip-{uuid4()}", f"ip-{uuid4()}"
    results = [is_refused(db, "demo", first, demo) for _ in range(PER_MINUTE + 1)]
    assert results[-1] is True
    assert is_refused(db, "demo", second, demo) is False


def test_the_demo_pool_does_not_block_real_accounts(db, own_site_counters, monkeypatch):
    monkeypatch.setattr(chat_limits, "DEMO_MESSAGES_PER_DAY", 2)
    demo = "demo.nonveg@example.com"
    results = [is_refused(db, "demo", f"ip-{uuid4()}", demo) for _ in range(3)]
    assert results == [False, False, True]
    assert is_refused(db, str(uuid4()), f"ip-{uuid4()}") is False


def test_refused_demo_messages_leave_the_site_pool_alone(db, own_site_counters, monkeypatch):
    monkeypatch.setattr(chat_limits, "DEMO_MESSAGES_PER_DAY", 2)
    monkeypatch.setattr(chat_limits, "SITE_MESSAGES_PER_DAY", 4)
    demo = "demo.nonveg@example.com"
    for _ in range(8):
        is_refused(db, "demo", f"ip-{uuid4()}", demo)
    assert is_refused(db, str(uuid4()), f"ip-{uuid4()}") is False


def test_one_impatient_person_does_not_block_their_whole_office(db, own_site_counters):
    person, office = str(uuid4()), f"ip-{uuid4()}"
    results = [is_refused(db, person, office) for _ in range(60)]
    assert results.count(False) == PER_MINUTE
    assert is_refused(db, str(uuid4()), office) is False


def test_the_site_stops_at_its_daily_limit(db, own_site_counters, monkeypatch):
    monkeypatch.setattr(chat_limits, "SITE_MESSAGES_PER_DAY", 2)
    results = [is_refused(db, str(uuid4()), f"ip-{uuid4()}") for _ in range(3)]
    assert results == [False, False, True]


def test_a_blocked_person_does_not_use_up_the_shared_pool(db, own_site_counters, monkeypatch):
    monkeypatch.setattr(chat_limits, "SITE_MESSAGES_PER_DAY", PER_MINUTE + 1)
    person = str(uuid4())
    for _ in range(20):
        is_refused(db, person, f"ip-{uuid4()}")
    assert is_refused(db, str(uuid4()), f"ip-{uuid4()}") is False


def test_strangers_cannot_lock_out_the_judge_account(db, own_site_counters, monkeypatch):
    monkeypatch.setattr(chat_limits, "SITE_MESSAGES_PER_DAY", 0)
    monkeypatch.setattr(get_settings(), "judge_email", "Judge@example.com")
    person = str(uuid4())
    ip = f"ip-{uuid4()}"
    results = [is_refused(db, person, ip, "judge@example.com") for _ in range(PER_MINUTE + 1)]
    assert results == [False] * PER_MINUTE + [True]
    assert is_refused(db, str(uuid4()), f"ip-{uuid4()}") is True


def test_the_site_stops_when_the_daily_money_is_spent(db, own_site_counters):
    chat_limits.record_spend(db, chat_limits.SITE_MICRODOLLARS_PER_DAY - 1)
    assert is_refused(db, str(uuid4()), f"ip-{uuid4()}") is False
    chat_limits.record_spend(db, 1)
    assert is_refused(db, str(uuid4()), f"ip-{uuid4()}") is True


def test_the_cost_of_a_turn_is_recorded(sign_up, play, db, own_site_counters, monkeypatch):
    client = sign_up()
    model = play("Hello")
    original = model.__class__.__call__

    async def costly(self, request):
        async for part in original(self, request):
            if not isinstance(part, str):
                part.cost_microdollars = 450
            yield part

    monkeypatch.setattr(ScriptedModel, "__call__", costly)
    send(client, "hi")
    spent = db.scalar(
        select(func.sum(RateLimit.count)).where(RateLimit.key == chat_limits.SPEND_KEY)
    )
    assert spent == 450
    assert count_attempt(db, chat_limits.SPEND_KEY, chat_limits.DAY) == 451


def test_judges_share_a_login_but_not_a_limit(db, own_site_counters, monkeypatch):
    monkeypatch.setattr(get_settings(), "judge_email", "judge@example.com")
    monkeypatch.setattr(chat_limits, "JUDGE_MESSAGES_PER_DAY", PER_MINUTE + 1)
    first, second = f"ip-{uuid4()}", f"ip-{uuid4()}"
    results = [is_refused(db, "judge", first, "judge@example.com") for _ in range(PER_MINUTE + 1)]
    assert results == [False] * PER_MINUTE + [True]
    assert is_refused(db, "judge", second, "judge@example.com") is False
    # The whole account stops at its own daily limit.
    assert is_refused(db, "judge", second, "judge@example.com") is True


def test_a_late_turn_does_not_overwrite_a_newer_one(sign_up, db):
    client = sign_up()
    user = db.get(User, user_id(client))
    old = chats.create_chat(db, user, "first")
    db.commit()
    db.expunge(old)
    newer = utc_now() + TURN_LIFETIME * 2
    db.execute(update(Chat).where(Chat.id == old.id).values(busy_until=newer))
    db.commit()
    old.messages = [{"role": "user", "text": "late"}]
    chats.finish_turn(db, old)
    saved = client.get(f"/api/chat/{old.id}").json()
    assert [message["text"] for message in saved["messages"]] == ["first"]
    assert saved["is_answering"] is True


def test_a_message_is_saved_before_the_answer(sign_up, play, monkeypatch, db):
    client = sign_up()
    play("Hello.")
    seen = []
    run = GenieTurn.run

    async def look_first(self, message):
        saved = db.scalar(select(Chat.messages).where(Chat.id == self.chat.id))
        seen.extend(saved)
        await run(self, message)

    monkeypatch.setattr(GenieTurn, "run", look_first)
    chat_id = send(client, "hi")[0]["chat_id"]
    assert [message["text"] for message in seen] == ["hi"]
    messages = client.get(f"/api/chat/{chat_id}").json()["messages"]
    assert [message["text"] for message in messages] == ["hi", "Hello."]
