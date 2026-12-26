import time
from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.exc import DisconnectionError
from sqlalchemy.orm import Session, sessionmaker

from backend.config import get_settings


def sqlalchemy_url(url: str) -> str:
    """Make a Neon connection string use the psycopg 3 driver."""
    if "://" not in url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    rest = url.split("://", 1)[1]
    return f"postgresql+psycopg://{rest}"


# A connection used this recently is still open, so asking again would only take time.
IDLE_SECONDS = 60

# Neon's pooler cannot keep prepared statements, so they are turned off.
engine = create_engine(
    sqlalchemy_url(get_settings().database_url),
    pool_size=5,
    max_overflow=10,
    pool_recycle=240,
    connect_args={"prepare_threshold": None},
)


@event.listens_for(engine, "checkin")
def note_last_use(connection, record) -> None:
    record.info["used_at"] = time.time()


@event.listens_for(engine, "checkout")
def check_idle_connection(connection, record, proxy) -> None:
    """The pool opens a new connection when an idle one turns out to be closed."""
    if time.time() - record.info.get("used_at", time.time()) < IDLE_SECONDS:
        return
    try:
        engine.dialect.do_ping(connection)
    except engine.dialect.loaded_dbapi.Error as error:
        raise DisconnectionError from error


SessionLocal = sessionmaker(engine, expire_on_commit=False)


def read_only(db: Session) -> None:
    """A single read needs no transaction, which saves two trips to the database."""
    if not db.in_transaction():
        db.connection(execution_options={"isolation_level": "AUTOCOMMIT"})


def get_db() -> Iterator[Session]:
    """Give each request its own database session."""
    with SessionLocal() as db:
        yield db
