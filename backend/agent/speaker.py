import asyncio
import base64
import logging
from collections.abc import Awaitable, Callable
from typing import Protocol

from backend.agent import voice
from backend.agent.phrases import list_clips, split_sentences

logger = logging.getLogger(__name__)


def take_known_start(text: str) -> tuple[list[str], str]:
    """Recordings for the first sentences, and the text that still needs the voice model."""
    sentences = split_sentences(text)
    clips = []
    while sentences and sentences[0] in list_clips():
        clips.append(list_clips()[sentences.pop(0)])
    return clips, " ".join(sentences)


class Wallet(Protocol):
    """Takes the most an answer can cost, and later gives back what was not used."""

    async def pay(self) -> None: ...

    async def settle(self, letters: int) -> None: ...


class Speaker:
    """Reads an answer aloud while the rest of it is still being made."""

    def __init__(self, emit: Callable[[dict], Awaitable[None]], wallet: Wallet):
        self.emit = emit
        self.wallet = wallet
        self.letters = 0
        self.waiting: list[dict] = []
        self.has_news = asyncio.Event()
        self.is_complete = False
        self.task = asyncio.create_task(self.read_all())

    def take(self, event: dict) -> None:
        """Called with everything the user sees. Only text and cards are read out."""
        if event["type"] in ("text", "card"):
            self.waiting.append(event)
            self.has_news.set()

    def end(self) -> None:
        """The answer is complete."""
        self.is_complete = True
        self.has_news.set()

    def stop(self) -> None:
        """Nobody listens any more, so no more sound is paid for."""
        self.task.cancel()

    async def wait(self) -> None:
        await asyncio.wait([self.task])

    async def read_all(self) -> None:
        # At the same time as the answer is made, so the voice never waits for it.
        payment = asyncio.create_task(self.wallet.pay())
        is_whole = False
        try:
            while text := await self.next_text():
                await self.read(text, payment)
            is_whole = True
        except Exception:
            logger.exception("The answer could not be read out")
        finally:
            await self.emit({"type": "spoken", "is_whole": is_whole})
            await asyncio.wait([payment])
            if payment.exception() is None:
                await self.wallet.settle(self.letters)

    async def read(self, text: str, payment: asyncio.Task) -> None:
        clips, rest = take_known_start(text)
        for clip in clips:
            await self.emit({"type": "clip", "name": clip})
        if not rest:
            return
        await payment
        self.letters += len(rest)
        async for sound in voice.speak(rest):
            data = base64.b64encode(sound).decode()
            await self.emit({"type": "sound", "data": data})

    async def next_text(self) -> str:
        """Everything new since the last time, or nothing at the end of the answer."""
        while not self.waiting:
            if self.is_complete:
                return ""
            self.has_news.clear()
            await self.has_news.wait()
        events, self.waiting = self.waiting, []
        text = "".join(event["text"] for event in events if event["type"] == "text")
        shown = [event["card"] for event in events if event["type"] == "card"]
        # An order card right after its own sentence has nothing to add.
        return voice.read_aloud({"text": text, "cards": shown}) or await self.next_text()
