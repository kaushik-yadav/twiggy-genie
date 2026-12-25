from ipaddress import IPv6Address, ip_address, ip_network
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.errors import TwiggyError
from backend.models import User
from backend.services.accounts import find_user_by_token

SESSION_COOKIE = "twiggy_session"

Database = Annotated[Session, Depends(get_db)]


# Declared this way so that both kinds of login appear in the API docs.
SessionToken = Annotated[str | None, Depends(APIKeyCookie(name=SESSION_COOKIE, auto_error=False))]
BearerToken = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def require_account_owner(session_token: SessionToken, db: Database) -> User:
    """Only a web login may read or change account settings."""
    user = find_user_by_token(db, session_token, ("session",)) if session_token else None
    if user is None:
        raise TwiggyError("NOT_LOGGED_IN", "Please log in.", 401)
    return user


def require_shopper(bearer: BearerToken, session_token: SessionToken, db: Database) -> User:
    """A web login or an MCP token may search, use the cart and order."""
    if bearer is None:
        return require_account_owner(session_token, db)
    user = find_user_by_token(db, bearer.credentials.strip(), ("mcp",))
    if user is None:
        raise TwiggyError("INVALID_TOKEN", "This token is invalid or expired.", 401)
    return user


AccountOwner = Annotated[User, Depends(require_account_owner)]
Shopper = Annotated[User, Depends(require_shopper)]


def group_ip(ip: str) -> str:
    """One home connection owns a whole IPv6 /64 block, so its addresses count as one."""
    try:
        address = ip_address(ip)
    except ValueError:
        return ip
    if not isinstance(address, IPv6Address):
        return ip
    if address.ipv4_mapped:
        return str(address.ipv4_mapped)
    return str(ip_network((address, 64), strict=False))


def client_ip(request: Request) -> str:
    """Trust x-real-ip only on Vercel, which overwrites any value the caller sends."""
    direct_ip = request.client.host if request.client else "unknown"
    if get_settings().is_deployed:
        return group_ip(request.headers.get("x-real-ip", direct_ip))
    return group_ip(direct_ip)
