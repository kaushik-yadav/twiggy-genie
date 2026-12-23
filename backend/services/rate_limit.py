from datetime import UTC, datetime

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.errors import TwiggyError
from backend.models import RateLimit


def enforce_rate_limit(db: Session, key: str, limit: int, window_seconds: int) -> None:
    """Count one attempt in the current time window and reject it when over the limit."""
    now = datetime.now(UTC).timestamp()
    window_start = datetime.fromtimestamp(now - now % window_seconds, UTC)
    statement = insert(RateLimit).values(key=key, window_start=window_start, count=1)
    statement = statement.on_conflict_do_update(
        index_elements=["key", "window_start"], set_={"count": RateLimit.count + 1}
    )
    count = db.scalar(statement.returning(RateLimit.count))
    if count == 1:
        db.execute(
            delete(RateLimit).where(RateLimit.key == key, RateLimit.window_start < window_start)
        )
    # Saved at once so that a failed request still counts.
    db.commit()
    if count > limit:
        raise TwiggyError("RATE_LIMITED", "Too many attempts. Please try again later.", 429)
