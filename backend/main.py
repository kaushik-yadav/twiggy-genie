from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.api import accounts, catalogue
from backend.errors import TwiggyError
from backend.mcp_server import build_mcp_app, mcp_server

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


@app.get("/api/health")
def health():
    return {"status": "ok"}


app.include_router(accounts.router)
app.include_router(catalogue.router)

# This mount matches every path, so it must stay after all other routes.
app.mount("/", mcp_app)
