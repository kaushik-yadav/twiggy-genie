from fastapi import APIRouter, Request, Response

from backend.api.dependencies import SESSION_COOKIE, AccountOwner, Database, client_ip
from backend.config import get_settings
from backend.models import User
from backend.schemas import (
    LoginInput,
    NewToken,
    PasswordChange,
    ProfileOutput,
    ProfileUpdate,
    RecordId,
    SignupInput,
    TokenInfo,
    TokenInput,
)
from backend.services import accounts, carts

router = APIRouter(prefix="/api", tags=["accounts"])


def start_session(db: Database, response: Response, user: User) -> None:
    token, _ = accounts.issue_token(db, user.id, "session", "Web login")
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(accounts.SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=get_settings().is_deployed,
        samesite="lax",
    )


@router.post("/auth/signup", status_code=201)
def signup(body: SignupInput, request: Request, response: Response, db: Database) -> ProfileOutput:
    accounts.limit_signups(db, client_ip(request))
    address = accounts.build_address(**body.address.model_dump())
    profile = body.model_dump(include={"diet", "allergens", "budget", "avatar"})
    user = accounts.create_user(db, body.email, body.password, body.name, profile, address)
    start_session(db, response, user)
    return user


@router.post("/auth/login")
def login(body: LoginInput, request: Request, response: Response, db: Database) -> ProfileOutput:
    user = accounts.log_in(db, client_ip(request), body.email.lower(), body.password)
    carts.reset_demo_cart(db, user)
    start_session(db, response, user)
    return user


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Database) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        accounts.delete_token(db, token)
    response.delete_cookie(SESSION_COOKIE)


@router.put("/auth/password", status_code=204)
def change_password(body: PasswordChange, request: Request, user: AccountOwner, db: Database):
    """Log out every other browser too. This one stays logged in."""
    token = request.cookies[SESSION_COOKIE]
    accounts.change_password(db, user, body.old_password, body.new_password, token)


@router.get("/me")
def read_profile(user: AccountOwner) -> ProfileOutput:
    return user


@router.patch("/me")
def update_profile(body: ProfileUpdate, user: AccountOwner, db: Database) -> ProfileOutput:
    changes = body.model_dump(exclude_unset=True, exclude={"address"})
    new_address = accounts.build_address(**body.address.model_dump()) if body.address else None
    accounts.update_profile(db, user, changes, new_address)
    return user


@router.get("/tokens")
def list_tokens(user: AccountOwner, db: Database) -> list[TokenInfo]:
    """The newest ones. Only a shared demo account can have more."""
    return accounts.list_mcp_tokens(db, user.id)[-accounts.MAX_MCP_TOKENS :]


@router.post("/tokens", status_code=201)
def create_token(body: TokenInput, request: Request, user: AccountOwner, db: Database) -> NewToken:
    accounts.limit_demo_tokens(db, user, client_ip(request))
    token, record = accounts.issue_token(db, user.id, "mcp", body.label)
    info = TokenInfo.model_validate(record)
    return NewToken(token=token, **info.model_dump())


@router.delete("/tokens/{token_id}", status_code=204)
def revoke_token(token_id: RecordId, user: AccountOwner, db: Database) -> None:
    accounts.revoke_mcp_token(db, user, token_id)
