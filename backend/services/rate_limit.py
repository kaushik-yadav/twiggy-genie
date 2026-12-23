from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.errors import TwiggyError
from backend.models import RateLimit, utc_now

KEEP_ROWS_FOR = timedelta(days=1)


def current_window(window_seconds: int) -> datetime:
    now = datetime.now(UTC).timestamp()
    return datetime.fromtimestamp(now - now % window_seconds, UTC)


def raise_rate_limited() -> None:
    raise TwiggyError("RATE_LIMITED", "Too many attempts. Please try again later.", 429)


def count_attempt(db: Session, key: str, window_seconds: int) -> int:
    """Add one attempt to the current time window and return the new count."""
    window_start = current_window(window_seconds)
    statement = insert(RateLimit).values(key=key, window_start=window_start, count=1)
    statement = statement.on_conflict_do_update(
        index_elements=["key", "window_start"], set_={"count": RateLimit.count + 1}
    )
    count = db.scalar(statement.returning(RateLimit.count))
    if count == 1:
        db.execute(delete(RateLimit).where(RateLimit.window_start < utc_now() - KEEP_ROWS_FOR))
    # Saved at once so that a failed request still counts.
    db.commit()
    return count


def enforce_rate_limit(db: Session, key: str, limit: int, window_seconds: int) -> None:
    """Count one attempt and reject it when over the limit."""
    if count_attempt(db, key, window_seconds) > limit:
        raise_rate_limited()


def reject_if_limit_reached(db: Session, key: str, limit: int, window_seconds: int) -> None:
    """Check a limit without counting this attempt."""
    statement = select(RateLimit.count).where(
        RateLimit.key == key, RateLimit.window_start == current_window(window_seconds)
    )
    count = db.scalar(statement) or 0
    if count >= limit:
        raise_rate_limited()
