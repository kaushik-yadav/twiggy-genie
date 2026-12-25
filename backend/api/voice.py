import logging
from collections.abc import Iterator
from itertools import chain
from typing import Annotated

from fastapi import APIRouter, Body, Header, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.agent import voice
from backend.api.dependencies import AccountOwner, Database, client_ip
from backend.api.streaming import NO_BUFFERING
from backend.errors import TwiggyError
from backend.schemas import RecordId
from backend.services import chat_limits, chats

# 40 seconds from a browser are about 160 KB, and up to 640 KB in Safari.
MOST_AUDIO_BYTES = 700_000
# As long as a chat message may be.
MOST_LETTERS = 500

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["genie"])


class HeardOutput(BaseModel):
    text: str


@router.post("/voice")
def write_down(
    audio: Annotated[bytes, Body(media_type="audio/webm", min_length=1)],
    content_type: Annotated[str, Header()],
    request: Request,
    user: AccountOwner,
    db: Database,
) -> HeardOutput:
    """Turn a short recording into text. The recording is not kept."""
    audio_type = content_type.split(";")[0].strip().lower()
    if audio_type not in voice.AUDIO_TYPES:
        raise TwiggyError("INVALID_INPUT", "Send a webm, mp4, ogg or wav recording.", 422)
    if len(audio) > MOST_AUDIO_BYTES:
        raise TwiggyError("TOO_LONG", "That was too long. Please keep it under 40 seconds.", 413)
    ip = client_ip(request)
    chat_limits.count_voice(db, user, ip, "hear")
    reserved = voice.highest_hearing_cost(audio)
    chat_limits.reserve_voice_money(db, user, ip, reserved)
    # Hand the connection back while the model listens.
    db.close()
    try:
        text, cost = voice.write_down(audio, audio_type)
    except Exception as error:
        logger.exception("The recording could not be written down")
        chat_limits.correct_voice_money(db, user, ip, -reserved)
        message = "I could not hear that. Please try again, or type your message."
        raise TwiggyError("VOICE_UNAVAILABLE", message, 503) from error
    chat_limits.correct_voice_money(db, user, ip, cost - reserved)
    return HeardOutput(text=text[:MOST_LETTERS])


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
    chat_limits.reserve_voice_money(db, user, ip, cost)
    db.close()
    try:
        sound = start_speaking(text)
    except Exception as error:
        logger.exception("The answer could not be read out")
        chat_limits.correct_voice_money(db, user, ip, -cost)
        message = "Genie's voice is not available right now."
        raise TwiggyError("VOICE_UNAVAILABLE", message, 503) from error
    return StreamingResponse(sound, media_type="audio/pcm", headers=NO_BUFFERING)


def start_speaking(text: str) -> Iterator[bytes]:
    """Wait for the first sound, so a failure is still a proper error the page can handle."""
    sound = voice.speak(text)
    return chain([next(sound)], sound)
