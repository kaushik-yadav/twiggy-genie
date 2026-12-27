from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException

from backend.api import accounts, carts, catalogue, chat, evaluation, orders, places, voice
from backend.config import get_settings
from backend.errors import TwiggyError, error_body, invalid_input_body
from backend.mcp_server import build_mcp_app, mcp_server
from backend.schemas import ErrorOutput
from backend.warm_up import start_warm_up
from backend.web import PAGE_HEADERS, WEB_FOLDER, WEB_PAGE, WebAssets

mcp_app = build_mcp_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Keep the MCP session manager running while the app is up."""
    if get_settings().is_deployed:
        start_warm_up()
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)


@app.exception_handler(TwiggyError)
def show_twiggy_error(request: Request, error: TwiggyError) -> JSONResponse:
    body = error_body(error.code, error.message, error.details)
    return JSONResponse(body, status_code=error.status)


@app.exception_handler(RequestValidationError)
def show_invalid_input(request: Request, error: RequestValidationError) -> JSONResponse:
    return JSONResponse(invalid_input_body(error.errors()), status_code=422)


@app.exception_handler(HTTPException)
def show_http_error(request: Request, error: HTTPException) -> JSONResponse:
    """Cover requests the framework refuses itself, such as unreadable JSON."""
    body = error_body("BAD_REQUEST", str(error.detail), {})
    return JSONResponse(body, status_code=error.status_code)


@app.exception_handler(Exception)
def show_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Hide the details from the caller. The server still writes the full error to its log."""
    body = error_body("SERVER_ERROR", "Something went wrong.", {})
    return JSONResponse(body, status_code=500)


@app.get("/", include_in_schema=False)
def home() -> Response:
    """The web app, or the API docs when it has not been built."""
    if not WEB_PAGE.exists():
        return RedirectResponse("/docs")
    return FileResponse(WEB_PAGE, headers=PAGE_HEADERS)


app.mount("/assets", WebAssets(directory=WEB_FOLDER / "assets", check_dir=False))


@app.get("/api/health")
def health():
    return {"status": "ok"}


ERROR_RESPONSES = {status: {"model": ErrorOutput} for status in (400, 401, 404, 409, 422, 429)}
for api in (accounts, places, catalogue, carts, orders, chat, voice, evaluation):
    app.include_router(api.router, responses=ERROR_RESPONSES)


@app.api_route(
    "/api/{path:path}",
    # OPTIONS is here so that browsers only get permission to call /mcp, not /api.
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    include_in_schema=False,
)
def unknown_route(path: str) -> None:
    """Answer in the same error format as every other route."""
    raise TwiggyError("NOT_FOUND", "There is no such endpoint. See /docs.", 404)


# This mount matches every path, so it must stay after all other routes.
app.mount("/", mcp_app)
