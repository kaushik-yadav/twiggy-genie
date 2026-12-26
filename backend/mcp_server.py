import json
import logging

from anyio.to_thread import run_sync
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
)
from pydantic import BaseModel, ValidationError
from starlette.middleware.cors import CORSMiddleware

from backend.config import SITE_URL
from backend.database import SessionLocal
from backend.errors import TwiggyError, error_body, invalid_input_body
from backend.mcp_tools import TOOLS
from backend.models import User
from backend.schemas import ChatLimits
from backend.services.accounts import find_user_by_token

INVALID_CALL = "Some arguments are invalid, so nothing was done or saved."
SEND_LIMITS_AGAIN = " Send the call again, with every allergy or diet it had."
# An assistant that only drops the refused field would lose the allergy.
SAVE_LIMITS_FIRST = (
    " If the user named an allergy or diet, save it with save_limits, then call this again."
)
CLEAR_FIRST = " Clear the cart first, then save any allergy or diet with save_limits."
PRICE_LIMIT_FIELD = " A price limit goes in max_total."
# What many assistants send for arguments they do not use.
UNUSED_VALUES = {"", "null", "none", "any", "all"}

logger = logging.getLogger(__name__)

INSTRUCTIONS = """Order food from Twiggy for the signed-in user.

1. Find dishes with search_restaurants, then add them with add_to_cart.
2. Call preview_order, show the result to the user, and ask if they want to order.
3. Call place_order only after the user says yes to that preview.
4. Above Rs 2,000, place_order asks for a second confirmation. Ask the user again.

The user's saved diet and allergies always apply and cannot be switched off. When the user names \
another allergy, diet or price limit, save it with save_limits first. \
Tell them if the total is above their usual budget.
If nothing suitable is found, say so and offer an alternative instead of swapping silently."""


def find_access(token: str) -> AccessToken | None:
    with SessionLocal() as db:
        # One read needs no transaction, which saves two trips to the database on every call.
        db.connection(execution_options={"isolation_level": "AUTOCOMMIT"})
        user = find_user_by_token(db, token.strip(), ("mcp", "genie"))
    if user is None:
        return None
    return AccessToken(token=token, client_id=user.id, subject=user.id, scopes=[])


class TwiggyTokenVerifier(TokenVerifier):
    """Accept only Twiggy MCP tokens and Genie's own. The SDK answers 401 to anything else."""

    async def verify_token(self, token: str) -> AccessToken | None:
        return await run_sync(find_access, token)


def error_result(body: dict) -> CallToolResult:
    # Text only: some clients check structured content against the success schema.
    text = json.dumps(body, ensure_ascii=False)
    return CallToolResult(content=[TextContent(type="text", text=text)], is_error=True)


def is_unused(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower() in UNUSED_VALUES)


def explain_invalid_call(name: str, input_model: type[BaseModel], given: dict) -> str:
    """Say what to do next, so that no allergy or price limit is lost on the way."""
    if issubclass(input_model, ChatLimits):
        return INVALID_CALL + SEND_LIMITS_AGAIN
    if given.keys() <= input_model.model_fields.keys():
        return INVALID_CALL
    if name == "clear_cart":
        return INVALID_CALL + CLEAR_FIRST
    if name == "preview_order":
        return INVALID_CALL + PRICE_LIMIT_FIELD + SAVE_LIMITS_FIRST
    return INVALID_CALL + SAVE_LIMITS_FIRST


def run_tool(user_id: str, name: str, arguments: dict) -> CallToolResult:
    """Check the arguments, run one tool for one user, and turn failures into readable errors."""
    tool = TOOLS.get(name)
    if tool is None:
        return error_result(error_body("UNKNOWN_TOOL", "There is no such tool.", {}))
    given = {key: value for key, value in arguments.items() if not is_unused(value)}
    try:
        body = tool.input_model.model_validate(given)
        with SessionLocal() as db:
            user = db.get(User, user_id)
            if user is None:
                raise TwiggyError("INVALID_TOKEN", "This token is invalid or expired.", 401)
            output = tool.run(db, user, body)
    except ValidationError as error:
        message = explain_invalid_call(name, tool.input_model, given)
        return error_result(invalid_input_body(error.errors(), message))
    except TwiggyError as error:
        return error_result(error_body(error.code, error.message, error.details))
    except Exception:
        logger.exception("Tool %s failed", name)
        return error_result(error_body("SERVER_ERROR", "Something went wrong.", {}))
    text = TextContent(type="text", text=output.model_dump_json())
    return CallToolResult(content=[text], structured_content=output.model_dump(mode="json"))


async def call_tool(context: ServerRequestContext, params: CallToolRequestParams) -> CallToolResult:
    """Run the tool on a worker thread, because the database calls block."""
    user_id = get_access_token().subject
    return await run_sync(run_tool, user_id, params.name, params.arguments or {})


async def list_tools(
    context: ServerRequestContext, params: PaginatedRequestParams | None
) -> ListToolsResult:
    tools = [
        Tool(
            name=name,
            description=tool.description,
            input_schema=tool.input_model.model_json_schema(),
            output_schema=tool.output_model.model_json_schema(mode="serialization"),
            annotations=tool.annotations,
        )
        for name, tool in TOOLS.items()
    ]
    return ListToolsResult(tools=tools)


mcp_server = Server(
    "Twiggy",
    version="1.0.0",
    instructions=INSTRUCTIONS,
    on_list_tools=list_tools,
    on_call_tool=call_tool,
)


def build_mcp_app():
    """Build the stateless HTTP app that serves /mcp and requires a bearer token."""
    app = mcp_server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        # The SDK only allows localhost by default, which would reject every request on Vercel.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        # Users copy their token from Twiggy, so there is no OAuth server to advertise.
        auth=AuthSettings(issuer_url=SITE_URL, resource_server_url=None),
        token_verifier=TwiggyTokenVerifier(),
    )
    # Lets MCP clients that run in a browser connect. Only the bearer token gives access.
    return CORSMiddleware(app, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
