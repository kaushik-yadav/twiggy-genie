import json
from contextlib import asynccontextmanager

from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client


class McpUser:
    """One user's connection to /mcp, through the official client."""

    def __init__(self, client: Client):
        self.client = client

    async def call(self, tool: str, **arguments) -> dict:
        """Call a tool that should work, and return its structured output."""
        result = await self.client.call_tool(tool, arguments)
        assert not result.is_error, result.content[0].text
        return result.structured_content

    async def error(self, tool: str, **arguments) -> dict:
        """Call a tool that should fail, and return its error."""
        result = await self.client.call_tool(tool, arguments)
        assert result.is_error, result.content[0].text
        return json.loads(result.content[0].text)["error"]


@asynccontextmanager
async def connect(url: str, token: str, mode: str = "auto"):
    headers = {"Authorization": f"Bearer {token}"}
    async with create_mcp_http_client(headers=headers) as http:
        async with Client(streamable_http_client(url, http_client=http), mode=mode) as client:
            yield McpUser(client)
