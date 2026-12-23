from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel

mcp_server = MCPServer("Twiggy", instructions="Order food from Twiggy.")


class PingResult(BaseModel):
    message: str


@mcp_server.tool()
def ping() -> PingResult:
    """Check that the server is reachable."""
    return PingResult(message="pong")


def build_mcp_app():
    """Build the stateless HTTP app that serves /mcp."""
    # The SDK only allows localhost by default, which would reject every request on Vercel.
    security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    return mcp_server.streamable_http_app(stateless_http=True, transport_security=security)
