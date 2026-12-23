from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from backend.models import AccessToken, User, utc_now
from backend.services.accounts import hash_token
from tests.conftest import PASSWORD


def signup_body(**changes):
    body = {
        "email": f"{uuid4()}@example.com",
        "password": PASSWORD,
        "name": "Asha",
        "diet": "veg",
        "address": {"line": "12 MG Road", "city": "Bengaluru"},
    }
    return body | changes


def test_signup_login_logout(new_client):
    client = new_client()
    body = signup_body(allergens=["Peanuts"], budget=400, diet="Vegetarian")
    profile = client.post("/api/auth/signup", json=body).json()
    assert (profile["diet"], profile["allergens"], profile["budget"]) == ("veg", ["peanut"], 400)
    assert "password" not in str(profile)
    client.post("/api/auth/logout")
    assert client.get("/api/me").status_code == 401
    login = {"email": body["email"].upper(), "password": PASSWORD}
    assert client.post("/api/auth/login", json=login).status_code == 200
    assert client.get("/api/me").json()["id"] == profile["id"]


def test_logout_ends_the_session_on_the_server(sign_up, new_client):
    client = sign_up()
    stolen_cookie = client.cookies["twiggy_session"]
    client.post("/api/auth/logout")
    thief = new_client()
    thief.cookies.set("twiggy_session", stolen_cookie)
    assert thief.get("/api/me").status_code == 401


def test_session_cookie_is_protected(new_client):
    response = new_client().post("/api/auth/signup", json=signup_body())
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_wrong_password_and_unknown_email_look_the_same(new_client):
    client = new_client()
    body = signup_body()
    client.post("/api/auth/signup", json=body)
    wrong = client.post("/api/auth/login", json={"email": body["email"], "password": "nope"})
    unknown_email = f"{uuid4()}@example.com"
    unknown = client.post("/api/auth/login", json={"email": unknown_email, "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_duplicate_email_ignores_case(new_client):
    client = new_client()
    body = signup_body()
    client.post("/api/auth/signup", json=body)
    body["email"] = body["email"].upper()
    assert client.post("/api/auth/signup", json=body).status_code == 409


@pytest.mark.parametrize(
    "changes",
    [
        {"diet": "keto"},
        {"password": "short"},
        {"email": "not-an-email"},
        {"budget": -5},
        {"budget": 0},
        {"address": {"line": "x", "city": "Kolkata"}},
        {"address": {"line": "", "city": "Pune"}},
    ],
)
def test_bad_signup_is_rejected(new_client, changes):
    assert new_client().post("/api/auth/signup", json=signup_body(**changes)).status_code == 422


def test_address_must_be_near_its_city(new_client):
    address = {"line": "x", "city": "Pune", "lat": 28.6, "lng": 77.2}
    response = new_client().post("/api/auth/signup", json=signup_body(address=address))
    assert response.json()["error"]["code"] == "ADDRESS_OUTSIDE_CITY"


def test_profile_update_changes_only_sent_fields(sign_up):
    client = sign_up(diet="veg", allergens=["soy"], budget=300)
    updated = client.patch(
        "/api/me", json={"budget": None, "address": {"line": "2", "city": "pune"}}
    )
    profile = updated.json()
    assert (profile["diet"], profile["allergens"], profile["budget"]) == ("veg", ["soy"], None)
    assert profile["address"]["city"] == "Pune"
    assert client.patch("/api/me", json={"diet": None}).status_code == 422


def test_tokens_are_hashed_and_only_shown_once(sign_up, db):
    client = sign_up()
    created = client.post("/api/tokens", json={"label": "Cursor"}).json()
    record = db.scalar(select(AccessToken).where(AccessToken.id == created["id"]))
    assert record.token_hash == hash_token(created["token"])
    assert created["token"] not in client.get("/api/tokens").text


def test_mcp_token_cannot_manage_the_account(sign_up, new_client):
    token = sign_up().post("/api/tokens", json={}).json()["token"]
    client = new_client()
    client.headers["authorization"] = f"Bearer {token}"
    assert client.get("/api/me").status_code == 401
    assert client.patch("/api/me", json={"allergens": []}).status_code == 401
    assert client.post("/api/tokens", json={}).status_code == 401


def test_user_cannot_revoke_another_users_token(sign_up):
    owner, attacker = sign_up(), sign_up()
    token_id = owner.post("/api/tokens", json={}).json()["id"]
    assert attacker.delete(f"/api/tokens/{token_id}").status_code == 404
    assert len(owner.get("/api/tokens").json()) == 1
    assert owner.delete(f"/api/tokens/{token_id}").status_code == 204


def test_expired_session_is_rejected(sign_up, db):
    client = sign_up()
    user_id = client.get("/api/me").json()["id"]
    past = utc_now() - timedelta(seconds=1)
    db.execute(update(AccessToken).where(AccessToken.user_id == user_id).values(expires_at=past))
    db.commit()
    assert client.get("/api/me").status_code == 401


def test_password_is_stored_hashed(sign_up, db):
    user_id = sign_up().get("/api/me").json()["id"]
    stored = db.scalar(select(User.password_hash).where(User.id == user_id))
    assert stored.startswith("$argon2id$")


def test_repeated_login_attempts_are_limited(new_client):
    login = {"email": f"{uuid4()}@example.com", "password": "guess"}
    statuses = [new_client().post("/api/auth/login", json=login).status_code for _ in range(11)]
    assert statuses == [401] * 10 + [429]
