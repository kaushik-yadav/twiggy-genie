import hashlib
import secrets
from datetime import timedelta
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, contains_eager, joinedload

from backend.database import read_only
from backend.errors import TwiggyError
from backend.geo import CITY_CENTRES, MAX_KM_FROM_CENTRE, distance_km
from backend.models import AccessToken, Address, Cart, User, utc_now
from backend.services.allergens import normalise_allergens
from backend.services.rate_limit import count_attempt, enforce_rate_limit, reject_if_limit_reached

SESSION_LIFETIME = timedelta(days=7)
MCP_TOKEN_LIFETIME = timedelta(days=60)
TOKEN_LIFETIMES = {
    "session": SESSION_LIFETIME,
    "mcp": MCP_TOKEN_LIFETIME,
}
MAX_MCP_TOKENS = 10
# High, so that a visitor cannot push out the tokens other visitors are using.
MAX_DEMO_TOKENS = 500
EVAL_USER_LIFETIME = timedelta(days=7)
# Their password is in the README, so nobody may change them for everyone else.
DEMO_EMAILS = {"demo.veg@example.com", "demo.nonveg@example.com"}
# High, because this limit also stops the real user until the hour ends.
FAILED_LOGINS_PER_HOUR = 1000
# The first guesses of any attacker, among passwords long enough to be accepted.
COMMON_PASSWORDS = set(
    "12345678 123456789 1234567890 password password1 password123 passw0rd qwertyui qwerty123 "
    "qwertyuiop 11111111 00000000 abcd1234 abc12345 iloveyou welcome1 welcome123 admin123 "
    "letmein1 india123 1q2w3e4r sunshine princess football".split()
)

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


def limit_signups(db: Session, ip: str) -> None:
    enforce_rate_limit(db, f"signup:{ip}", limit=20, window_seconds=3600)


def refuse_common_password(password: str) -> None:
    if password.lower() in COMMON_PASSWORDS:
        raise TwiggyError("WEAK_PASSWORD", "This password is too common. Please choose another.")


def create_user(
    db: Session, email: str, password: str, name: str, profile: dict, address: Address
) -> User:
    refuse_common_password(password)
    user = User(
        email=email.lower(),
        password_hash=password_hasher.hash(password),
        name=name,
        address=address,
        diet=profile["diet"],
        allergens=normalise_allergens(profile["allergens"]),
        budget=profile["budget"],
        avatar=profile.get("avatar", "momo"),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise TwiggyError("EMAIL_TAKEN", "An account with this email exists.", 409) from error
    return user


def limit_eval_tokens(db: Session, ip: str) -> None:
    enforce_rate_limit(db, f"eval-token:{ip}", limit=300, window_seconds=3600)


def delete_old_eval_users(db: Session) -> None:
    """Remove test users past their lifetime. Their carts, orders and tokens go with them."""
    old_users = (
        select(User.id)
        .where(User.is_eval, User.created_at < utc_now() - EVAL_USER_LIFETIME)
        .limit(100)
        # Skips users that another request is already deleting.
        .with_for_update(skip_locked=True)
    )
    db.execute(delete(User).where(User.id.in_(old_users.scalar_subquery())))


def create_eval_user(
    db: Session, diet: str, allergens: list[str], city: str, budget: int | None
) -> User:
    """Create a separate user for one automated test. Without a password it cannot log in."""
    delete_old_eval_users(db)
    user = User(
        email=f"eval-{uuid4()}@example.com",
        password_hash=None,
        name="Eval User",
        address=build_address("1 Test Street", city, None, None),
        diet=diet,
        allergens=normalise_allergens(allergens),
        budget=budget,
        is_eval=True,
    )
    db.add(user)
    db.commit()
    return user


def lock_profile(db: Session, user: User, will_change: bool = False) -> None:
    """Read the latest profile, and make other changes to it wait until this one is saved."""
    both_rows = select(User).join(User.address).options(contains_eager(User.address))
    statement = both_rows.where(User.id == user.id)
    locked = statement.with_for_update(read=not will_change, key_share=will_change)
    db.scalars(locked.execution_options(populate_existing=True)).one()


def refuse_demo_account(user: User) -> None:
    if user.email in DEMO_EMAILS:
        message = "This shared demo account cannot be changed. Please sign up for your own."
        raise TwiggyError("DEMO_ACCOUNT", message, 403)


def update_profile(db: Session, user: User, changes: dict, new_address: Address | None) -> None:
    """Change only the given fields."""
    refuse_demo_account(user)
    # Taken before the profile, in the same order as when an order is placed.
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id).with_for_update())
    lock_profile(db, user, will_change=True)
    if cart and cart.extra_diets and changes.get("diet", user.diet) != user.diet:
        # A new diet in Account replaces the one named in chat.
        cart.extra_diets = []
        cart.version += 1
    if "allergens" in changes:
        changes["allergens"] = normalise_allergens(changes["allergens"])
    for name, value in changes.items():
        setattr(user, name, value)
    if new_address is not None:
        for name in ("line", "city", "lat", "lng"):
            setattr(user.address, name, getattr(new_address, name))
    db.commit()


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


def log_in(db: Session, ip: str, email: str, password: str) -> User:
    """Check the login limits, then the password."""
    enforce_rate_limit(db, f"login-ip:{ip}", limit=50, window_seconds=900)
    # The key includes the IP so that a stranger's guesses cannot lock out the real user.
    enforce_rate_limit(db, f"login:{ip}:{email}", limit=10, window_seconds=900)
    if email in DEMO_EMAILS:
        # The password is public, so a lock would only keep visitors out.
        return check_login(db, email, password)
    account_key = f"login-account:{email}"
    reject_if_limit_reached(db, account_key, limit=FAILED_LOGINS_PER_HOUR, window_seconds=3600)
    try:
        return check_login(db, email, password)
    except TwiggyError:
        count_attempt(db, account_key, window_seconds=3600)
        raise


def change_password(
    db: Session, user: User, old_password: str, new_password: str, session_token: str
) -> None:
    """Needs the old password, and logs out every other browser. MCP tokens stay."""
    refuse_demo_account(user)
    # Counted per account, so an open browser cannot be used to guess the password.
    enforce_rate_limit(db, f"password:{user.id}", limit=10, window_seconds=3600)
    lock_profile(db, user, will_change=True)
    try:
        password_hasher.verify(user.password_hash or UNKNOWN_USER_HASH, old_password)
    except VerificationError as error:
        db.rollback()
        raise TwiggyError("WRONG_PASSWORD", "The old password is incorrect.", 403) from error
    refuse_common_password(new_password)
    user.password_hash = password_hasher.hash(new_password)
    db.execute(
        delete(AccessToken).where(
            AccessToken.user_id == user.id,
            AccessToken.kind == "session",
            AccessToken.token_hash != hash_token(session_token),
        )
    )
    db.commit()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def limit_demo_tokens(db: Session, user: User, ip: str) -> None:
    """Other accounts have their own small limit, but everyone shares the demo ones."""
    if user.email in DEMO_EMAILS:
        enforce_rate_limit(db, f"demo-token:{ip}", limit=20, window_seconds=86_400)


def make_room_for_token(db: Session, user_id: str) -> None:
    """Refuse a token over the limit. A shared demo account loses its oldest one instead."""
    tokens = list_mcp_tokens(db, user_id)
    email = db.scalar(select(User.email).where(User.id == user_id))
    is_demo = email in DEMO_EMAILS
    if len(tokens) < (MAX_DEMO_TOKENS if is_demo else MAX_MCP_TOKENS):
        return
    if not is_demo:
        message = f"You already have {MAX_MCP_TOKENS} tokens. Revoke one first."
        raise TwiggyError("TOKEN_LIMIT", message, 409)
    db.delete(tokens[0])


def issue_token(db: Session, user_id: str, kind: str, label: str) -> tuple[str, AccessToken]:
    """Create a token. The plain value is returned once and never stored."""
    if kind == "mcp":
        # Requests for one user take turns, so together they cannot pass the token limit.
        db.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))
    db.execute(
        delete(AccessToken).where(
            AccessToken.user_id == user_id, AccessToken.expires_at <= utc_now()
        )
    )
    if kind == "mcp":
        make_room_for_token(db, user_id)
    plain_token = f"twiggy_{kind}_{secrets.token_urlsafe(32)}"
    record = AccessToken(
        user_id=user_id,
        kind=kind,
        label=label,
        token_hash=hash_token(plain_token),
        expires_at=utc_now() + TOKEN_LIFETIMES[kind],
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
        .options(joinedload(User.address))
    )
    read_only(db)
    user = db.scalar(statement)
    # Hand the connection back, or waiting requests could hold every connection and stall.
    db.commit()
    return user


def list_mcp_tokens(db: Session, user_id: str) -> list[AccessToken]:
    statement = select(AccessToken).where(AccessToken.user_id == user_id, AccessToken.kind == "mcp")
    return list(db.scalars(statement.order_by(AccessToken.created_at)))


def revoke_mcp_token(db: Session, user: User, token_id: str) -> None:
    refuse_demo_account(user)
    statement = delete(AccessToken).where(
        AccessToken.id == token_id, AccessToken.user_id == user.id, AccessToken.kind == "mcp"
    )
    result = db.execute(statement)
    db.commit()
    if result.rowcount == 0:
        raise TwiggyError("TOKEN_NOT_FOUND", "No such token.", 404)


def delete_token(db: Session, token: str) -> None:
    db.execute(delete(AccessToken).where(AccessToken.token_hash == hash_token(token)))
    db.commit()
