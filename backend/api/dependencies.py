from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.errors import TwiggyError
from backend.models import User
from backend.services.accounts import find_user_by_token

SESSION_COOKIE = "twiggy_session"

Database = Annotated[Session, Depends(get_db)]


def read_bearer_token(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        return None
    return token.strip() or None


def require_account_owner(request: Request, db: Database) -> User:
    """Only a web login may read or change account settings."""
    token = request.cookies.get(SESSION_COOKIE)
    user = find_user_by_token(db, token, ("session",)) if token else None
    if user is None:
        raise TwiggyError("NOT_LOGGED_IN", "Please log in.", 401)
    return user


def require_shopper(request: Request, db: Database) -> User:
    """A web login or an MCP token may search, use the cart and order."""
    token = read_bearer_token(request)
    if token is None:
        return require_account_owner(request, db)
    user = find_user_by_token(db, token, ("mcp",))
    if user is None:
        raise TwiggyError("INVALID_TOKEN", "This token is invalid or expired.", 401)
    return user


AccountOwner = Annotated[User, Depends(require_account_owner)]
Shopper = Annotated[User, Depends(require_shopper)]


def client_ip(request: Request) -> str:
    """Vercel overwrites x-real-ip, so callers cannot fake it on the live site."""
    fallback = request.client.host if request.client else "unknown"
    return request.headers.get("x-real-ip", fallback)
