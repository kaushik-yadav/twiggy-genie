import asyncio
import logging
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import aclosing
from itertools import chain
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool as run_sync
from fastapi.responses import StreamingResponse
from pydantic import AfterValidator, Field

from backend.agent import voice
from backend.api.dependencies import AccountOwner, Database, client_ip
from backend.api.streaming import NO_BUFFERING, format_event
from backend.database import SessionLocal
from backend.errors import TwiggyError
from backend.schemas import RecordId, StrictInput
from backend.services import chat_limits, chats
from backend.services.chat_limits import VoiceCharge

# A function on Vercel may run for 300 seconds, and the call must end before that.
LONGEST_SECONDS = {"dictation": 90, "call": 285}
MOST_SECONDS_AHEAD = 15

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["genie"])


def allow_only_sound(offer: str) -> str:
    """A data channel would let a changed page send commands and hours of sound to OpenAI."""
    parts = [line for line in offer.splitlines() if line.startswith("m=")]
    if len(parts) != 1 or not parts[0].startswith("m=audio "):
        raise ValueError("The offer must have one audio part and nothing else")
    return offer


class LiveVoiceInput(StrictInput):
    offer: Annotated[
        str,
        Field(min_length=10, max_length=20_000, pattern="^v=0", description="WebRTC SDP"),
        AfterValidator(allow_only_sound),
    ]
    use: Literal["dictation", "call"]


async def finish_live_call(charge: VoiceCharge, call_id: str, seconds: int) -> None:
    """End the call at OpenAI, and keep only what it really cost."""
    try:
        await voice.end_live_call(call_id)
    except Exception:
        logger.exception("The live call could not be ended")
        return
    cost = seconds * voice.HEARING_MICRODOLLARS_PER_SECOND

    def give_back() -> None:
        with SessionLocal() as db:
            chat_limits.settle_voice_money(db, charge, cost)

    await run_sync(give_back)


async def hold_live_call(
    charge: VoiceCharge, answer: str, call_id: str, longest: int
) -> AsyncIterator[str]:
    """Pass on the words, and end the call when the time is up or the page is gone."""
    started = time.monotonic()
    elapsed = 0.0
    counted = 0
    is_ready = False
    try:
        yield format_event({"answer": answer, "seconds": longest})
        async with aclosing(voice.follow_live_call(call_id)) as heard_parts:
            async for heard in heard_parts:
                elapsed = time.monotonic() - started
                counted += heard.seconds
                # More sound than time has passed can only come from a changed page.
                if elapsed > longest or counted > elapsed + MOST_SECONDS_AHEAD:
                    break
                if not is_ready:
                    is_ready = True
                    yield format_event({"ready": True})
                elif heard.words:
                    yield format_event({"words": heard.words})
                else:
                    # Writing to a closed page fails, and that is how its end is noticed.
                    yield ": still here\n\n"
    except Exception:
        logger.exception("The live call broke off")
    finally:
        elapsed = time.monotonic() - started
        seconds = 1 + round(max(elapsed, counted))
        finishing = asyncio.create_task(finish_live_call(charge, call_id, seconds))
        await asyncio.shield(finishing)


@router.post("/voice/live")
async def hear_live(
    body: LiveVoiceInput, request: Request, user: AccountOwner, db: Database
) -> StreamingResponse:
    """Write down speech while it is spoken. The sound goes to OpenAI and is not kept."""
    ip = client_ip(request)
    longest = LONGEST_SECONDS[body.use]
    most = longest * voice.HEARING_MICRODOLLARS_PER_SECOND

    def count() -> VoiceCharge:
        chat_limits.count_voice(db, user, ip, "hear")
        charge = chat_limits.reserve_voice_money(db, user, ip, most)
        # Hand the connection back, because a call can take minutes.
        db.close()
        return charge

    charge = await run_sync(count)
    try:
        answer, call_id = await voice.open_live_call(body.offer)
    except Exception as error:
        logger.exception("The live call could not be opened")
        await run_sync(chat_limits.settle_voice_money, db, charge, 0)
        message = "Live voice did not start. Please try again, or type your message."
        raise TwiggyError("VOICE_UNAVAILABLE", message, 503) from error
    events = hold_live_call(charge, answer, call_id, longest)
    return StreamingResponse(events, media_type="text/event-stream", headers=NO_BUFFERING)


# It takes no text, so nobody can use the paid voice for words of their own.
@router.post("/chat/{chat_id}/speech")
def speak_last_answer(
    chat_id: RecordId, request: Request, user: AccountOwner, db: Database
) -> StreamingResponse:
    """Genie's last answer in this chat as raw sound: 24 kHz, 16-bit, mono."""
    chat = chats.find_chat(db, user, chat_id)
    answers = [message for message in chat.messages if message["role"] == "assistant"]
    text = voice.read_aloud(answers[-1]) if answers else ""
    if not text:
        raise TwiggyError("NOTHING_TO_SAY", "There is no answer to read out yet.", 404)
    ip = client_ip(request)
    chat_limits.count_voice(db, user, ip, "speak")
    cost = len(text) * voice.SPEAKING_MICRODOLLARS_PER_LETTER
    charge = chat_limits.reserve_voice_money(db, user, ip, cost)
    db.close()
    try:
        sound = start_speaking(text)
    except Exception as error:
        logger.exception("The answer could not be read out")
        chat_limits.settle_voice_money(db, charge, 0)
        message = "Genie's voice is not available right now."
        raise TwiggyError("VOICE_UNAVAILABLE", message, 503) from error
    return StreamingResponse(sound, media_type="audio/pcm", headers=NO_BUFFERING)


def start_speaking(text: str) -> Iterator[bytes]:
    """Wait for the first sound, so a failure is still a proper error the page can handle."""
    sound = voice.speak(text)
    return chain([next(sound)], sound)
