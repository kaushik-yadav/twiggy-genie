import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

from anyio.to_thread import run_sync
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.agent import voice
from backend.agent.loop import GenieTurn
from backend.agent.speaker import Speaker
from backend.agent.tools import connect_own_tools
from backend.api.dependencies import AccountOwner, Database, client_ip
from backend.api.streaming import NO_BUFFERING, format_event
from backend.database import SessionLocal, read_only
from backend.errors import TwiggyError
from backend.models import Chat, User
from backend.schemas import ChatInput, RecordId
from backend.services import carts, catalogue, chat_limits, chats, orders
from backend.services.chat_limits import VoiceCharge
from backend.views import show_usual_order

TURN_SECONDS = 90
INDIA = timezone(timedelta(hours=5, minutes=30))

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["genie"])
# Keeps running turns alive when the browser that started them goes away.
running_turns: set[asyncio.Task] = set()


class ChatOutput(BaseModel):
    chat_id: str
    messages: list[dict]
    is_answering: bool


def describe_user(db: Database, user: User) -> dict:
    """What the model may know about the user. Name, email and street stay out."""
    usual = orders.find_usual_order(db, user)
    return {
        "city": user.address.city,
        "saved_diet": user.diet,
        "saved_allergies": user.allergens,
        "usual_budget": user.budget,
        "cuisines_in_city": catalogue.list_cuisines(db, user.address.city),
        "time_in_india": datetime.now(INDIA).strftime("%A %H:%M"),
        "usual_order": show_usual_order(usual).model_dump() if usual else None,
    }


def load_context(user: User) -> dict:
    with SessionLocal() as db:
        read_only(db)
        return describe_user(db, user)


def save_turn(chat: Chat, microdollars: int) -> None:
    """The cost is saved first, so nothing that goes wrong later can hide it."""
    with SessionLocal() as db:
        chat_limits.record_spend(db, microdollars)
        chats.finish_turn(db, chat)


class VoiceWallet:
    """The money for reading one answer aloud."""

    def __init__(self, user: User, ip: str):
        self.user = user
        self.ip = ip
        self.charge: VoiceCharge | None = None

    async def pay(self) -> None:
        await run_sync(self.take_most)

    async def settle(self, letters: int) -> None:
        await run_sync(self.give_back, letters)

    def take_most(self) -> None:
        most = voice.LONGEST_SPEECH * voice.SPEAKING_MICRODOLLARS_PER_LETTER
        with SessionLocal() as db:
            chat_limits.count_voice(db, self.user, self.ip, "speak")
            self.charge = chat_limits.reserve_voice_money(db, self.user, self.ip, most)

    def give_back(self, letters: int) -> None:
        cost = letters * voice.SPEAKING_MICRODOLLARS_PER_LETTER
        with SessionLocal() as db:
            chat_limits.settle_voice_money(db, self.charge, cost)


async def answer(
    chat: Chat, user: User, body: ChatInput, events: asyncio.Queue, speaker: Speaker | None
) -> None:
    """Run one turn, save it, and end the event stream with None."""

    async def emit(event: dict) -> None:
        await events.put(event)
        if speaker:
            speaker.take(event)

    turn = None
    try:
        async with asyncio.timeout(TURN_SECONDS):
            # Only a message that needs the model waits for these facts.
            facts = asyncio.create_task(run_sync(load_context, user))
            async with connect_own_tools(user.id) as tools:
                options = {"script": body.script, "is_call": body.is_call}
                turn = GenieTurn(chat, facts, tools, emit, **options)
                await turn.run(body.message)
    except Exception:
        logger.exception("Genie could not finish a turn")
        if turn is None:
            # This message was never read, so the next yes must not answer an older question.
            chat.pending = None
        text = "I could not finish that. If you had said yes to an order, check Orders first."
        await events.put({"type": "error", "message": text})
    if speaker:
        speaker.end()
    try:
        await run_sync(save_turn, chat, turn.usage.cost_microdollars if turn else 0)
    finally:
        # The page can go on from here, while the rest is still read aloud.
        await events.put({"type": "done"})
        if speaker:
            await speaker.wait()
        await events.put(None)


async def stream_events(chat: Chat, user: User, body: ChatInput, ip: str) -> AsyncIterator[str]:
    events: asyncio.Queue = asyncio.Queue()
    speaker = Speaker(events.put, VoiceWallet(user, ip)) if body.is_call else None
    task = asyncio.create_task(answer(chat, user, body, events, speaker))
    running_turns.add(task)
    task.add_done_callback(running_turns.discard)
    try:
        yield format_event({"type": "chat", "chat_id": chat.id})
        while (event := await events.get()) is not None:
            yield format_event(event)
    finally:
        # The answer goes on without the page, but only a listener needs the voice.
        if speaker:
            speaker.stop()


# Only a web login may chat, so test tokens cannot spend money on the model.
@router.post("")
def send_message(
    body: ChatInput, request: Request, user: AccountOwner, db: Database
) -> StreamingResponse:
    """Send Genie a message. The reply is a stream of server-sent events."""
    ip = client_ip(request)
    # Claimed before counting, so a wrong or busy chat never uses up a limit.
    if body.chat_id:
        chat = chats.claim_chat(db, user, body.chat_id, body.ask_id, body.message)
    else:
        chat = chats.create_chat(db, user, body.message)
    try:
        # Saves the message and its count together, or neither of them.
        chat_limits.count_message(db, user, ip)
    except TwiggyError:
        db.rollback()
        if body.chat_id:
            chats.drop_question(db, user, body.chat_id)
        raise
    if not body.chat_id and not body.keep_limits:
        carts.start_new_chat(db, user)
    # Hand the connection back now, or a few open streams would use up all of them.
    db.close()
    # The turn adds the message itself.
    chat.messages = chat.messages[:-1]
    return StreamingResponse(
        stream_events(chat, user, body, ip), media_type="text/event-stream", headers=NO_BUFFERING
    )


@router.get("/{chat_id}")
def read_chat(chat_id: RecordId, user: AccountOwner, db: Database) -> ChatOutput:
    chat = chats.find_chat(db, user, chat_id)
    return ChatOutput(chat_id=chat.id, messages=chat.messages, is_answering=chats.is_busy(chat))
