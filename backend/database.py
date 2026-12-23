from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.config import get_settings


def sqlalchemy_url(url: str) -> str:
    """Make a Neon connection string use the psycopg 3 driver."""
    if "://" not in url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    rest = url.split("://", 1)[1]
    return f"postgresql+psycopg://{rest}"


# Neon's pooler cannot keep prepared statements, so they are turned off.
engine = create_engine(
    sqlalchemy_url(get_settings().database_url),
    pool_size=5,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=240,
    connect_args={"prepare_threshold": None},
)

SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """Give each request its own database session."""
    with SessionLocal() as db:
        yield db
