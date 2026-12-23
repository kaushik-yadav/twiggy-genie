from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.mcp_server import build_mcp_app, mcp_server

mcp_app = build_mcp_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Keep the MCP session manager running while the app is up."""
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# This mount matches every path, so it must stay after all other routes.
app.mount("/", mcp_app)
