from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse

from backend.api import accounts, carts, catalogue, evaluation, orders
from backend.errors import TwiggyError
from backend.mcp_server import build_mcp_app, mcp_server
from backend.schemas import ErrorOutput

mcp_app = build_mcp_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Keep the MCP session manager running while the app is up."""
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)


@app.exception_handler(TwiggyError)
def show_twiggy_error(request: Request, error: TwiggyError) -> JSONResponse:
    body = {"code": error.code, "message": error.message, "details": error.details}
    return JSONResponse({"error": body}, status_code=error.status)


@app.exception_handler(RequestValidationError)
def show_invalid_input(request: Request, error: RequestValidationError) -> JSONResponse:
    """Name the bad fields without echoing their values, which may include a password."""
    fields = []
    for problem in error.errors():
        location = ".".join(str(part) for part in problem["loc"])
        fields.append({"field": location, "message": problem["msg"]})
    body = {"code": "INVALID_INPUT", "message": "Some fields are invalid.", "details": fields}
    return JSONResponse({"error": body}, status_code=422)


@app.exception_handler(Exception)
def show_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Hide the details from the caller. The server still writes the full error to its log."""
    body = {"code": "SERVER_ERROR", "message": "Something went wrong.", "details": {}}
    return JSONResponse({"error": body}, status_code=500)


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    """Show the API docs until the web app is built."""
    return RedirectResponse("/docs")


@app.get("/api/health")
def health():
    return {"status": "ok"}


ERROR_RESPONSES = {status: {"model": ErrorOutput} for status in (400, 401, 404, 409, 422, 429)}
for api in (accounts, catalogue, carts, orders, evaluation):
    app.include_router(api.router, responses=ERROR_RESPONSES)


@app.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
def unknown_route(path: str) -> None:
    """Answer in the same error format as every other route."""
    raise TwiggyError("NOT_FOUND", "There is no such endpoint. See /docs.", 404)


# This mount matches every path, so it must stay after all other routes.
app.mount("/", mcp_app)
