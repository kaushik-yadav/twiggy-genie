import json
from contextlib import asynccontextmanager

from backend.agent.llm import ModelReply, ModelRequest, ToolCall
from backend.agent.loop import GenieTurn
from backend.agent.scope import Scope, cut_out
from backend.agent.tools import connect_tools
from backend.models import Chat


class ScriptedModel:
    """Plays fixed replies in place of a real model, and records what it was shown."""

    def __init__(self, *replies: str | list[tuple[str, dict]]):
        self.replies = list(replies)
        self.requests: list[ModelRequest] = []

    async def __call__(self, request: ModelRequest):
        self.requests.append(request)
        reply = self.replies.pop(0)
        text = reply if isinstance(reply, str) else ""
        calls = [] if isinstance(reply, str) else reply
        if text:
            yield text
        tool_calls = [
            ToolCall(f"call-{number}", name, arguments)
            for number, (name, arguments) in enumerate(calls)
        ]
        yield ModelReply(text, tool_calls, "scripted", raw=[])

    def everything_shown(self) -> str:
        """All text and tool definitions sent to the model."""
        shown = []
        for request in self.requests:
            shown.append(request.instructions + json.dumps(request.tools))
            shown.extend(entry.text for entry in request.entries)
        return "\n".join(shown)


async def keep_everything(message: str, last_answer: str) -> Scope:
    """Plays a scope check that finds only food."""
    return Scope(message)


class GenieUser:
    """One user talking to Genie over the real MCP server."""

    def __init__(self, url: str, token: str):
        self.url = url
        self.token = token
        self.context = {"city": "Bengaluru"}
        self.chat = Chat(
            id="chat", user_id="user", messages=[], pending=None, asked_last_turn=False
        )

    @asynccontextmanager
    async def tools(self):
        async with connect_tools(f"{self.url}/mcp", self.token) as tools:
            yield tools

    async def call(self, name: str, **arguments) -> dict:
        async with self.tools() as tools:
            result = await tools.call(name, arguments)
        assert result.ok, result.body
        return result.body

    async def send(
        self,
        message: str,
        *replies,
        model: ScriptedModel | None = None,
        food_part=None,
        script="hinglish",
        is_call=False,
    ):
        """Send one message. The model must use up all of its scripted replies."""
        model = model or ScriptedModel(*replies)
        events = []

        async def emit(event: dict) -> None:
            events.append(event)

        async def find_food(text: str, last_answer: str) -> Scope:
            if food_part is None:
                return Scope(text)
            return Scope(food_part, left_out=cut_out(text, [food_part] if food_part else []))

        async with self.tools() as tools:
            options = {"script": script, "is_call": is_call}
            turn = GenieTurn(self.chat, self.context, tools, emit, model, find_food, **options)
            await turn.run(message)
        assert model.replies == []
        turn.events = events
        turn.model = model
        return turn
