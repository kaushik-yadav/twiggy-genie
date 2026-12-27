import asyncio
import json
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import import_module
from typing import TYPE_CHECKING, Literal

from anyio.to_thread import run_sync

from backend.config import get_settings

if TYPE_CHECKING:
    from openai import AsyncOpenAI

TIMEOUT_SECONDS = 30
# Nine of ten replies are complete before this.
LATE_SECONDS = 1.1
MAX_OUTPUT_TOKENS = 2000

logger = logging.getLogger(__name__)


class ModelUnavailable(Exception):
    """Neither the main model nor the backup answered."""


@dataclass(frozen=True)
class Price:
    """Dollars per million tokens, which is the same as millionths of a dollar per token."""

    input: float
    cached_input: float
    output: float


OPENAI_PRICE = Price(input=0.10, cached_input=0.01, output=0.50)


@dataclass
class Message:
    """Text for the model. Notes come from our code, not from the user."""

    role: Literal["user", "assistant", "note"]
    text: str


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict | None


@dataclass
class ToolOutput:
    call: ToolCall
    text: str


@dataclass
class ModelReply:
    text: str
    tool_calls: list[ToolCall]
    provider: str
    # The provider's own items. Sending them back keeps the model's reasoning between calls.
    raw: object = None
    cost_microdollars: int = 0


Entry = Message | ModelReply | ToolOutput


@dataclass
class ModelRequest:
    instructions: str
    entries: list[Entry]
    tools: list[dict] = field(default_factory=list)


def cost_in_microdollars(price: Price, fresh: int, cached: int, output: int) -> int:
    return round(fresh * price.input + cached * price.cached_input + output * price.output)


def drop_broken_characters(value):
    """Postgres cannot store NUL or half of an emoji, so a reply with one could not be saved."""
    if isinstance(value, str):
        kept = [char for char in value if char != "\0" and not "\ud800" <= char <= "\udfff"]
        return "".join(kept)
    if isinstance(value, list):
        return [drop_broken_characters(item) for item in value]
    if isinstance(value, dict):
        return {
            drop_broken_characters(name): drop_broken_characters(item)
            for name, item in value.items()
        }
    return value


def parse_arguments(text: str) -> dict | None:
    """Return None when the model wrote something that is not a JSON object."""
    try:
        arguments = json.loads(text or "{}")
    except ValueError:
        return None
    return arguments if isinstance(arguments, dict) else None


@lru_cache
def openai_client() -> "AsyncOpenAI":
    # Loaded here, so that the page and the cart do not wait for it when the server starts.
    from openai import AsyncOpenAI

    key = get_settings().openai_api_key
    return AsyncOpenAI(api_key=key, timeout=TIMEOUT_SECONDS, max_retries=1)


def openai_items(entry: Entry) -> list:
    if isinstance(entry, Message):
        role = "developer" if entry.role == "note" else entry.role
        return [{"role": role, "content": entry.text}]
    if isinstance(entry, ToolOutput):
        return [
            {"type": "function_call_output", "call_id": entry.call.id, "output": entry.text},
        ]
    return list(entry.raw)


async def ask_openai(request: ModelRequest) -> ModelReply:
    """A few replies hang for seconds, so a late one gets a second try beside it."""
    first = asyncio.create_task(read_reply(request))
    tries = {first}
    try:
        await asyncio.wait(tries, timeout=LATE_SECONDS)
        if not first.done():
            tries.add(asyncio.create_task(read_reply(request)))
        reply = await first_success(tries)
        # A try that was stopped is paid for too.
        reply.cost_microdollars *= len(tries)
    finally:
        for task in tries:
            task.cancel()
    return reply


async def first_success(tries: set[asyncio.Task]) -> ModelReply:
    """The first reply that worked. Fails only when every try has failed."""
    waiting = tries
    while True:
        done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            if not task.exception() or not waiting:
                return task.result()


async def read_reply(request: ModelRequest) -> ModelReply:
    items = [item for entry in request.entries for item in openai_items(entry)]
    tools = [{"type": "function", "strict": False, **tool} for tool in request.tools]
    call = openai_client().responses.create(
        model=get_settings().openai_model,
        instructions=request.instructions,
        input=items,
        tools=tools,
        reasoning={"effort": "low"},
        max_output_tokens=MAX_OUTPUT_TOKENS,
        # Conversations are not kept at OpenAI.
        store=False,
        # The whole reply is needed, but it is complete sooner as a stream.
        stream=True,
    )
    async with await call as stream:
        async for event in stream:
            if event.type in ("response.completed", "response.incomplete"):
                return read_openai_response(event.response)
            if event.type in ("response.failed", "error"):
                break
    raise RuntimeError("OpenAI could not finish the reply")


def read_openai_response(response) -> ModelReply:
    calls = [
        ToolCall(item.call_id, item.name, parse_arguments(item.arguments))
        for item in response.output
        if item.type == "function_call"
    ]
    usage = response.usage
    cached = usage.input_tokens_details.cached_tokens or 0
    fresh = usage.input_tokens - cached
    return ModelReply(
        text=response.output_text,
        tool_calls=calls,
        provider="openai",
        raw=response.output,
        cost_microdollars=cost_in_microdollars(OPENAI_PRICE, fresh, cached, usage.output_tokens),
    )


async def ask_gemini(request: ModelRequest) -> ModelReply:
    # Loaded only when needed, because it makes the server start more than a second later.
    # On a thread, so that nobody else waits for it.
    gemini = await run_sync(import_module, "backend.agent.gemini")
    return await gemini.ask(request)


def list_providers(request: ModelRequest) -> list:
    """OpenAI first. Once Gemini has taken over a turn, it finishes that turn."""
    replies = [entry for entry in request.entries if isinstance(entry, ModelReply)]
    if any(reply.provider == "gemini" for reply in replies):
        return [ask_gemini]
    return [ask_openai, ask_gemini]


async def ask_model(request: ModelRequest) -> ModelReply:
    """The complete reply, because it is checked before anyone sees it."""
    for ask in list_providers(request):
        try:
            return await ask(request)
        except Exception:
            logger.exception("%s failed", ask.__name__)
    raise ModelUnavailable
