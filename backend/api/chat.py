import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

from anyio.to_thread import run_sync
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.agent.loop import GenieTurn
from backend.agent.replies import read_goodbye
from backend.agent.tools import connect_tools
from backend.api.dependencies import AccountOwner, Database, client_ip
from backend.api.streaming import NO_BUFFERING, format_event
from backend.config import get_settings
from backend.database import SessionLocal
from backend.errors import TwiggyError
from backend.models import Chat, User
from backend.schemas import ChatInput, RecordId
from backend.services import accounts, carts, catalogue, chat_limits, chats, orders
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


def issue_genie_token(user_id: str) -> str:
    with SessionLocal() as db:
        token, _ = accounts.issue_token(db, user_id, "genie", "Genie")
    return token


def delete_genie_token(token: str) -> None:
    with SessionLocal() as db:
        accounts.delete_token(db, token)


def load_context(user_id: str) -> dict:
    with SessionLocal() as db:
        return describe_user(db, db.get_one(User, user_id))


def save_turn(chat: Chat, microdollars: int) -> None:
    """The cost is saved first, so nothing that goes wrong later can hide it."""
    with SessionLocal() as db:
        chat_limits.record_spend(db, microdollars)
        chats.finish_turn(db, chat)


async def answer(chat: Chat, body: ChatInput, events: asyncio.Queue) -> None:
    """Run one turn, save it, and end the event stream with None."""
    token = None
    turn = None
    try:
        async with asyncio.timeout(TURN_SECONDS):
            loading = asyncio.create_task(run_sync(load_context, chat.user_id))
            token = await run_sync(issue_genie_token, chat.user_id)
            async with connect_tools(get_settings().genie_mcp_url, token) as tools:
                options = {"script": body.script, "is_call": body.is_call}
                turn = GenieTurn(chat, await loading, tools, events.put, **options)
                await turn.run(body.message)
    except Exception:
        logger.exception("Genie could not finish a turn")
        if turn is None:
            # This message was never read, so the next yes must not answer an older question.
            chat.pending = None
        text = "I could not finish that. If you had said yes to an order, check Past orders first."
        await events.put({"type": "error", "message": text})
    try:
        await run_sync(save_turn, chat, turn.usage.cost_microdollars if turn else 0)
    finally:
        # The page goes on from here, so it never waits for the tidying up.
        await events.put({"type": "done"})
        try:
            if token:
                await run_sync(delete_genie_token, token)
        finally:
            await events.put(None)


async def stream_events(chat: Chat, body: ChatInput) -> AsyncIterator[str]:
    events: asyncio.Queue = asyncio.Queue()
    task = asyncio.create_task(answer(chat, body, events))
    running_turns.add(task)
    task.add_done_callback(running_turns.discard)
    is_quick = read_goodbye(body.message) is not None
    await events.put({"type": "chat", "chat_id": chat.id, "is_quick": is_quick})
    while (event := await events.get()) is not None:
        yield format_event(event)


# Only a web login may chat, so test tokens cannot spend money on the model.
@router.post("")
def send_message(
    body: ChatInput, request: Request, user: AccountOwner, db: Database
) -> StreamingResponse:
    """Send Genie a message. The reply is a stream of server-sent events."""
    # Claimed before counting, so a wrong or busy chat never uses up a limit.
    chat = chats.claim_chat(db, user, body.chat_id, body.ask_id) if body.chat_id else None
    try:
        chat_limits.count_message(db, user, client_ip(request))
    except TwiggyError:
        if chat:
            chats.release_refused_chat(db, chat)
        raise
    if chat is None:
        chat = chats.create_chat(db, user)
        if not body.keep_limits:
            carts.start_new_chat(db, user)
    chats.save_message(db, chat, body.message)
    # Hand the connection back now, or a few open streams would use up all of them.
    db.close()
    return StreamingResponse(
        stream_events(chat, body), media_type="text/event-stream", headers=NO_BUFFERING
    )


@router.get("/{chat_id}")
def read_chat(chat_id: RecordId, user: AccountOwner, db: Database) -> ChatOutput:
    chat = chats.find_chat(db, user, chat_id)
    return ChatOutput(chat_id=chat.id, messages=chat.messages, is_answering=chats.is_busy(chat))
