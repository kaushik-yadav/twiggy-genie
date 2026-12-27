from functools import lru_cache

from google import genai
from google.genai import types

from backend.agent.llm import (
    MAX_OUTPUT_TOKENS,
    TIMEOUT_SECONDS,
    Entry,
    Message,
    ModelReply,
    ModelRequest,
    Price,
    ToolCall,
    ToolOutput,
    cost_in_microdollars,
)
from backend.config import get_settings

GEMINI_PRICE = Price(input=0.30, cached_input=0.03, output=2.50)


@lru_cache
def gemini_client() -> genai.Client:
    options = types.HttpOptions(timeout=TIMEOUT_SECONDS * 1000)
    return genai.Client(api_key=get_settings().gemini_api_key, http_options=options)


def gemini_content(entry: Entry) -> types.Content:
    """Gemini refuses tool calls it did not make itself, so those are described in a note.

    The note is never in the model's own voice, or Gemini would write its next call as text too.
    """
    if isinstance(entry, Message):
        role = "model" if entry.role == "assistant" else "user"
        text = f"(Note from Twiggy) {entry.text}" if entry.role == "note" else entry.text
        return types.Content(role=role, parts=[types.Part(text=text)])
    if isinstance(entry, ToolOutput):
        text = f"(Result of {entry.call.name}) {entry.text}"
        return types.Content(role="user", parts=[types.Part(text=text)])
    if entry.provider == "gemini":
        return entry.raw
    names = ", ".join(call.name for call in entry.tool_calls)
    text = f"(Note from Twiggy) These tools were already called: {names}. Results follow."
    return types.Content(role="user", parts=[types.Part(text=text)])


def gemini_contents(entries: list[Entry]) -> list[types.Content]:
    """Answer Gemini's own tool calls with real function responses."""
    contents = []
    for entry in entries:
        answers_gemini = isinstance(entry, ToolOutput) and entry.call.id.startswith("gemini-")
        if not answers_gemini:
            contents.append(gemini_content(entry))
            continue
        part = types.Part.from_function_response(
            name=entry.call.name, response={"result": entry.text}
        )
        previous = contents[-1]
        if previous.role == "user" and previous.parts[-1].function_response:
            previous.parts.append(part)
        else:
            contents.append(types.Content(role="user", parts=[part]))
    return contents


async def ask(request: ModelRequest) -> ModelReply:
    declarations = [
        types.FunctionDeclaration(
            name=tool["name"],
            description=tool["description"],
            parameters_json_schema=tool["parameters"],
        )
        for tool in request.tools
    ]
    config = types.GenerateContentConfig(
        system_instruction=request.instructions,
        tools=[types.Tool(function_declarations=declarations)] if declarations else None,
        max_output_tokens=MAX_OUTPUT_TOKENS,
    )
    response = await gemini_client().aio.models.generate_content(
        model=get_settings().gemini_model,
        contents=gemini_contents(request.entries),
        config=config,
    )
    content = response.candidates[0].content if response.candidates else None
    parts = (content.parts if content else None) or []
    if not parts:
        raise RuntimeError("Gemini sent an empty reply")
    return read_gemini_reply(parts, response.usage_metadata)


def read_gemini_reply(parts: list[types.Part], usage) -> ModelReply:
    calls = [
        ToolCall(f"gemini-{number}", part.function_call.name, dict(part.function_call.args or {}))
        for number, part in enumerate(parts)
        if part.function_call
    ]
    read = usage.prompt_token_count or 0
    cached = usage.cached_content_token_count or 0
    written = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
    return ModelReply(
        text="".join(part.text for part in parts if part.text and not part.thought),
        tool_calls=calls,
        provider="gemini",
        raw=types.Content(role="model", parts=parts),
        cost_microdollars=cost_in_microdollars(GEMINI_PRICE, read - cached, cached, written),
    )
