import hashlib
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.errors import TwiggyError
from backend.geo import CITY_CENTRES, MAX_KM_FROM_CENTRE, distance_km
from backend.models import AccessToken, Address, User, utc_now

SESSION_LIFETIME = timedelta(days=7)
MCP_TOKEN_LIFETIME = timedelta(days=60)

password_hasher = PasswordHasher()
# Checked when the email is unknown, so both failures take the same time.
UNKNOWN_USER_HASH = password_hasher.hash(secrets.token_urlsafe())


def build_address(line: str, city: str, lat: float | None, lng: float | None) -> Address:
    """Create an address, using the city centre when no location is given."""
    centre_lat, centre_lng = CITY_CENTRES[city]
    if lat is None or lng is None:
        return Address(line=line, city=city, lat=centre_lat, lng=centre_lng)
    if distance_km(lat, lng, centre_lat, centre_lng) > MAX_KM_FROM_CENTRE:
        raise TwiggyError("ADDRESS_OUTSIDE_CITY", f"That location is too far from {city}.")
    return Address(line=line, city=city, lat=lat, lng=lng)


def create_user(
    db: Session, email: str, password: str, name: str, profile: dict, address: Address
) -> User:
    user = User(
        email=email.lower(),
        password_hash=password_hasher.hash(password),
        name=name,
        address=address,
        **profile,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise TwiggyError("EMAIL_TAKEN", "An account with this email exists.", 409) from error
    return user


def check_login(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    stored_hash = user.password_hash if user else None
    try:
        password_hasher.verify(stored_hash or UNKNOWN_USER_HASH, password)
    except VerificationError:
        user = None
    if user is None or stored_hash is None:
        raise TwiggyError("LOGIN_FAILED", "Email or password is incorrect.", 401)
    return user


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, user_id: str, kind: str, label: str) -> tuple[str, AccessToken]:
    """Create a token. The plain value is returned once and never stored."""
    plain_token = f"twiggy_{kind}_{secrets.token_urlsafe(32)}"
    lifetime = SESSION_LIFETIME if kind == "session" else MCP_TOKEN_LIFETIME
    record = AccessToken(
        user_id=user_id,
        kind=kind,
        label=label,
        token_hash=hash_token(plain_token),
        expires_at=utc_now() + lifetime,
    )
    db.add(record)
    db.commit()
    return plain_token, record


def find_user_by_token(db: Session, token: str, kinds: tuple[str, ...]) -> User | None:
    statement = (
        select(User)
        .join(AccessToken, AccessToken.user_id == User.id)
        .where(
            AccessToken.token_hash == hash_token(token),
            AccessToken.kind.in_(kinds),
            AccessToken.expires_at > utc_now(),
        )
    )
    return db.scalar(statement)


def list_mcp_tokens(db: Session, user_id: str) -> list[AccessToken]:
    statement = select(AccessToken).where(AccessToken.user_id == user_id, AccessToken.kind == "mcp")
    return list(db.scalars(statement.order_by(AccessToken.created_at)))


def revoke_mcp_token(db: Session, user_id: str, token_id: str) -> None:
    statement = delete(AccessToken).where(
        AccessToken.id == token_id, AccessToken.user_id == user_id, AccessToken.kind == "mcp"
    )
    result = db.execute(statement)
    db.commit()
    if result.rowcount == 0:
        raise TwiggyError("TOKEN_NOT_FOUND", "No such token.", 404)


def end_session(db: Session, token: str) -> None:
    db.execute(delete(AccessToken).where(AccessToken.token_hash == hash_token(token)))
    db.commit()
