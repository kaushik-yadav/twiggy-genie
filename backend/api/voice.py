import logging
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from backend.agent import voice
from backend.api.dependencies import AccountOwner, Database, client_ip
from backend.errors import TwiggyError
from backend.schemas import StrictInput
from backend.services import chat_limits

LONGEST_SECONDS = {"dictation": 90, "call": 285}

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["genie"])


class LiveVoiceInput(StrictInput):
    use: Literal["dictation", "call"]


class LiveVoiceOutput(BaseModel):
    token: str = Field(description="Opens one connection that only writes down speech")
    setup: dict = Field(description="The first message on the connection. Changes are ignored")
    seconds: int


@router.post("/voice/live")
def hear_live(
    body: LiveVoiceInput, request: Request, user: AccountOwner, db: Database
) -> LiveVoiceOutput:
    """Let the page send its microphone straight to Google, which writes down the words."""
    ip = client_ip(request)
    longest = LONGEST_SECONDS[body.use]
    chat_limits.count_voice(db, user, ip, "hear")
    # Paid in full now, because only Google sees how long the page really listens.
    cost = longest * voice.HEARING_MICRODOLLARS_PER_SECOND
    charge = chat_limits.reserve_voice_money(db, user, ip, cost)
    db.close()
    try:
        token = voice.create_hearing_token(longest)
    except Exception as error:
        logger.exception("The live connection could not be prepared")
        chat_limits.settle_voice_money(db, charge, 0)
        message = "Live voice did not start. Please try again, or type your message."
        raise TwiggyError("VOICE_UNAVAILABLE", message, 503) from error
    return LiveVoiceOutput(token=token, setup=voice.HEARING, seconds=longest)
