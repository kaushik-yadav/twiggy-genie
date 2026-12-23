from fastapi import APIRouter, Request, Response

from backend.api.dependencies import SESSION_COOKIE, AccountOwner, Database, client_ip
from backend.config import get_settings
from backend.models import User
from backend.schemas import (
    LoginInput,
    NewToken,
    ProfileOutput,
    ProfileUpdate,
    SignupInput,
    TokenInfo,
    TokenInput,
)
from backend.services import accounts
from backend.services.rate_limit import enforce_rate_limit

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
    enforce_rate_limit(db, f"signup:{client_ip(request)}", limit=20, window_seconds=3600)
    address = accounts.build_address(**body.address.model_dump())
    profile = body.model_dump(include={"diet", "allergens", "budget"})
    user = accounts.create_user(db, body.email, body.password, body.name, profile, address)
    start_session(db, response, user)
    return user


@router.post("/auth/login")
def login(body: LoginInput, request: Request, response: Response, db: Database) -> ProfileOutput:
    enforce_rate_limit(db, f"login-ip:{client_ip(request)}", limit=50, window_seconds=900)
    enforce_rate_limit(db, f"login:{body.email.lower()}", limit=10, window_seconds=900)
    user = accounts.check_login(db, body.email, body.password)
    start_session(db, response, user)
    return user


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Database) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        accounts.end_session(db, token)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me")
def read_profile(user: AccountOwner) -> ProfileOutput:
    return user


@router.patch("/me")
def update_profile(body: ProfileUpdate, user: AccountOwner, db: Database) -> ProfileOutput:
    changes = body.model_dump(exclude_unset=True, exclude={"address"})
    for field, value in changes.items():
        setattr(user, field, value)
    if body.address is not None:
        new_address = accounts.build_address(**body.address.model_dump())
        for field in ("line", "city", "lat", "lng"):
            setattr(user.address, field, getattr(new_address, field))
    db.commit()
    return user


@router.get("/tokens")
def list_tokens(user: AccountOwner, db: Database) -> list[TokenInfo]:
    return accounts.list_mcp_tokens(db, user.id)


@router.post("/tokens", status_code=201)
def create_token(body: TokenInput, user: AccountOwner, db: Database) -> NewToken:
    token, record = accounts.issue_token(db, user.id, "mcp", body.label)
    info = TokenInfo.model_validate(record)
    return NewToken(token=token, **info.model_dump())


@router.delete("/tokens/{token_id}", status_code=204)
def revoke_token(token_id: str, user: AccountOwner, db: Database) -> None:
    accounts.revoke_mcp_token(db, user.id, token_id)
