import hashlib
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import text

load_dotenv()

TEST_DATABASE_URL = os.environ["TEST_DATABASE_URL"]
if not urlsplit(TEST_DATABASE_URL).path.endswith("_test"):
    raise RuntimeError("TEST_DATABASE_URL must point to a database whose name ends in _test")

# This must run before any backend module is imported.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
# Behave like the live site: secure cookies, and the caller's IP read from x-real-ip.
os.environ["VERCEL_ENV"] = "preview"

BACKEND_FOLDER = Path(__file__).parent.parent / "backend"
PASSWORD = "correct-horse-9"


def setup_fingerprint() -> str:
    """Changes whenever the tables or the dataset change."""
    digest = hashlib.sha256()
    for name in ("models.py", "seed.py", "data/restaurants.json", "data/dishes.json"):
        digest.update((BACKEND_FOLDER / name).read_bytes())
    return digest.hexdigest()


def pytest_configure(config):
    """Rebuild the test database once, only when its fingerprint is out of date."""
    is_worker = hasattr(config, "workerinput")
    if is_worker or config.option.collectonly:
        return
    from backend.database import engine
    from backend.models import Base
    from backend.seed import seed

    fingerprint = setup_fingerprint()
    with engine.begin() as connection:
        connection.execute(text("create table if not exists test_setup (fingerprint text)"))
        stored = connection.scalar(text("select fingerprint from test_setup"))
    if stored != fingerprint:
        Base.metadata.drop_all(engine)
        seed()
        with engine.begin() as connection:
            connection.execute(text("delete from test_setup"))
            connection.execute(
                text("insert into test_setup values (:value)"), {"value": fingerprint}
            )
    engine.dispose()


@pytest.fixture
def db():
    from backend.database import SessionLocal

    with SessionLocal() as session:
        yield session


@pytest.fixture
def new_client():
    """Return a function that opens a separate browser-like client with its own IP."""
    from backend.main import app

    def open_client() -> TestClient:
        ip_header = {"x-real-ip": f"test-{uuid4()}"}
        return TestClient(app, base_url="https://testserver", headers=ip_header)

    return open_client


@pytest.fixture
def sign_up(new_client):
    """Return a function that creates a user and gives back their logged-in client."""

    def create(city="Bengaluru", diet="nonveg", allergens=(), budget=None) -> TestClient:
        client = new_client()
        body = {
            "email": f"{uuid4()}@example.com",
            "password": PASSWORD,
            "name": "Test User",
            "diet": diet,
            "allergens": list(allergens),
            "budget": budget,
            "address": {"line": "1 Test Street", "city": city},
        }
        response = client.post("/api/auth/signup", json=body)
        assert response.status_code == 201, response.text
        return client

    return create
