from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.errors import TwiggyError
from backend.models import RateLimit, utc_now

KEEP_ROWS_FOR = timedelta(days=1)


@dataclass(frozen=True)
class Limit:
    """At most this many attempts for one key in each time window."""

    key: str
    count: int
    window_seconds: int


def current_window(window_seconds: int) -> datetime:
    now = datetime.now(UTC).timestamp()
    return datetime.fromtimestamp(now - now % window_seconds, UTC)


def raise_rate_limited() -> None:
    raise TwiggyError("RATE_LIMITED", "Too many attempts. Please try again later.", 429)


def count_attempt(db: Session, key: str, window_seconds: int, amount: int = 1) -> int:
    """Add to the count of the current time window and return the new count."""
    window_start = current_window(window_seconds)
    statement = insert(RateLimit).values(key=key, window_start=window_start, count=amount)
    statement = statement.on_conflict_do_update(
        index_elements=["key", "window_start"], set_={"count": RateLimit.count + amount}
    )
    count = db.scalar(statement.returning(RateLimit.count))
    if count == amount:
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


def count_together(db: Session, *groups: list[Limit]) -> list[Limit]:
    """Count one attempt against every limit, group by group, and return the limits it would pass.

    A refused attempt is not counted, so it never uses up a longer or a shared limit.
    """
    for limits in groups:
        passed = add_to_counts(db, limits) if limits else []
        if passed:
            db.rollback()
            return passed
    db.commit()
    return []


def add_to_counts(db: Session, limits: list[Limit]) -> list[Limit]:
    """Add one to every limit without saving, and return the limits now passed."""
    # Always in the same order, so two requests never wait for each other.
    ordered = sorted(limits, key=lambda limit: (limit.key, limit.window_seconds))
    rows = [
        {
            "key": name_window(limit),
            "window_start": current_window(limit.window_seconds),
            "count": 1,
        }
        for limit in ordered
    ]
    statement = insert(RateLimit).values(rows)
    statement = statement.on_conflict_do_update(
        index_elements=["key", "window_start"], set_={"count": RateLimit.count + 1}
    )
    counted = db.execute(statement.returning(RateLimit.key, RateLimit.count)).all()
    counts = {key: count for key, count in counted}
    return [limit for limit in ordered if counts[name_window(limit)] > limit.count]


def name_window(limit: Limit) -> str:
    """Two windows can start at the same moment, so the length is part of the key."""
    return f"{limit.key}:{limit.window_seconds}"


def seconds_left(limit: Limit) -> int:
    window_end = current_window(limit.window_seconds) + timedelta(seconds=limit.window_seconds)
    return max(1, round((window_end - utc_now()).total_seconds()))
