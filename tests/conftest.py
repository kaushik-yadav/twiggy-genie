import os
from urllib.parse import urlsplit

import pytest
from dotenv import load_dotenv

load_dotenv()

TEST_DATABASE_URL = os.environ["TEST_DATABASE_URL"]
if not urlsplit(TEST_DATABASE_URL).path.endswith("_test"):
    raise RuntimeError("TEST_DATABASE_URL must point to a database whose name ends in _test")

# This must run before any backend module is imported.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL


def pytest_configure(config):
    """Rebuild and seed the test database once, before any worker starts."""
    is_worker = hasattr(config, "workerinput")
    if is_worker or config.option.collectonly:
        return
    from backend.database import engine
    from backend.models import Base
    from backend.seed import seed

    Base.metadata.drop_all(engine)
    seed()
    engine.dispose()


@pytest.fixture
def db():
    from backend.database import SessionLocal

    with SessionLocal() as session:
        yield session
