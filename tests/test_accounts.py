import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from backend.database import SessionLocal, sqlalchemy_url
from backend.errors import TwiggyError
from backend.models import AccessToken, RateLimit, User, utc_now
from backend.seed import DEMO_PASSWORD, DEMO_USERS
from backend.services.accounts import (
    DEMO_EMAILS,
    MAX_MCP_TOKENS,
    build_address,
    find_user_by_token,
    hash_token,
    limit_demo_tokens,
    update_profile,
)
from backend.services.rate_limit import current_window, enforce_rate_limit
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
    assert "secure" in cookie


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
    assert client.patch("/api/me", json={"allergies": ["peanut"]}).status_code == 422


def test_overlapping_address_changes_do_not_mix(sign_up):
    client = sign_up(city="Pune")
    user_id = client.get("/api/me").json()["id"]
    with SessionLocal() as slow_request:
        user = slow_request.get(User, user_id)
        assert user.address.city == "Pune"
        slow_request.commit()
        client.patch("/api/me", json={"address": {"line": "1 New Road", "city": "Delhi"}})
        update_profile(slow_request, user, {}, build_address("2 MG Road", "Pune", None, None))
    address = client.get("/api/me").json()["address"]
    assert (address["line"], address["city"]) == ("2 MG Road", "Pune")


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
    del client.headers["authorization"]
    client.cookies.set("twiggy_session", token)
    assert client.get("/api/me").status_code == 401


def test_a_session_is_not_a_bearer_token_and_a_bad_one_never_falls_back(sign_up):
    client = sign_up()
    assert client.get("/api/cart").status_code == 200
    for bearer in ("wrong", client.cookies["twiggy_session"]):
        response = client.get("/api/cart", headers={"authorization": f"Bearer {bearer}"})
        assert response.status_code == 401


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


def change_password(client, old: str, new: str):
    body = {"old_password": old, "new_password": new}
    return client.put("/api/auth/password", json=body)


def test_a_new_password_logs_out_every_other_browser(new_client):
    first, second = new_client(), new_client()
    body = signup_body()
    first.post("/api/auth/signup", json=body)
    login = {"email": body["email"], "password": body["password"]}
    second.post("/api/auth/login", json=login)
    token = first.post("/api/tokens", json={"label": "Cursor"}).json()["token"]

    assert change_password(first, body["password"], "a-brand-new-one").status_code == 204
    assert first.get("/api/me").status_code == 200
    assert second.get("/api/me").status_code == 401
    assert second.post("/api/auth/login", json=login).status_code == 401
    login["password"] = "a-brand-new-one"
    assert second.post("/api/auth/login", json=login).status_code == 200
    # An assistant is not a browser. Its token has its own Revoke button.
    headers = {"Authorization": f"Bearer {token}"}
    assert new_client().get("/api/cart", headers=headers).status_code == 200
    assert change_password(new_client(), "a", "a-brand-new-one").status_code == 401


def test_a_password_change_needs_the_old_one_and_a_good_new_one(new_client, still_clock):
    client = new_client()
    body = signup_body()
    client.post("/api/auth/signup", json=body)
    assert change_password(client, body["password"], "short").status_code == 422
    common = change_password(client, body["password"], "password123")
    assert common.json()["error"]["code"] == "WEAK_PASSWORD"
    for _ in range(9):
        wrong = change_password(client, "not-this-one", "a-brand-new-one")
        assert (wrong.status_code, wrong.json()["error"]["code"]) == (403, "WRONG_PASSWORD")
    # Even the right one has to wait now.
    assert change_password(client, body["password"], "a-brand-new-one").status_code == 429


def test_repeated_login_attempts_are_limited(new_client, still_clock):
    email = f"{uuid4()}@example.com"
    client = new_client()
    statuses = []
    for number in range(11):
        written_email = email.upper() if number % 2 else email
        login = {"email": written_email, "password": "guess"}
        statuses.append(client.post("/api/auth/login", json=login).status_code)
    assert statuses == [401] * 10 + [429]


def test_failed_logins_from_many_addresses_are_limited(new_client, monkeypatch, still_clock):
    monkeypatch.setattr("backend.services.accounts.FAILED_LOGINS_PER_HOUR", 2)
    body = signup_body()
    new_client().post("/api/auth/signup", json=body)
    login = {"email": body["email"], "password": PASSWORD}
    good_logins = [new_client().post("/api/auth/login", json=login) for _ in range(3)]
    assert [response.status_code for response in good_logins] == [200] * 3
    for expected in (401, 401, 429):
        guess = new_client().post("/api/auth/login", json=login | {"password": "guess"})
        assert guess.status_code == expected


def test_rate_limit_window_has_the_requested_length():
    # The current window of a billion seconds runs from 2001 to 2033.
    assert current_window(10**9) == datetime(2001, 9, 9, 1, 46, 40, tzinfo=UTC)


def test_old_rate_limit_rows_are_removed(db):
    old_key, new_key = f"old-{uuid4()}", f"new-{uuid4()}"
    db.add(RateLimit(key=old_key, window_start=utc_now() - timedelta(days=2), count=1))
    db.commit()
    enforce_rate_limit(db, new_key, limit=1, window_seconds=900)
    assert list(db.scalars(select(RateLimit.key).where(RateLimit.key.in_([old_key, new_key])))) == [
        new_key
    ]


def test_a_stranger_cannot_lock_out_the_real_user(new_client, still_clock):
    victim, attacker = new_client(), new_client()
    body = signup_body()
    victim.post("/api/auth/signup", json=body)
    login = {"email": body["email"], "password": PASSWORD}
    for _ in range(11):
        attacker.post("/api/auth/login", json=login | {"password": "guess"})
    assert attacker.post("/api/auth/login", json=login).status_code == 429
    assert victim.post("/api/auth/login", json=login).status_code == 200


def test_logins_from_one_address_are_limited(new_client, monkeypatch, still_clock):
    monkeypatch.setattr("backend.services.accounts.check_login", refuse_login)
    client = new_client()

    def try_login(number):
        login = {"email": f"{number}-{uuid4()}@example.com", "password": "guess"}
        return client.post("/api/auth/login", json=login).status_code

    with ThreadPoolExecutor(8) as pool:
        statuses = list(pool.map(try_login, range(51)))
    assert sorted(statuses) == [401] * 50 + [429]


def refuse_login(*_):
    raise TwiggyError("LOGIN_FAILED", "No", 401)


def test_signups_from_one_address_are_limited(new_client, still_clock):
    client = new_client()
    bad_address = {"line": "x", "city": "Pune", "lat": 0, "lng": 0}
    body = signup_body(address=bad_address)
    statuses = [client.post("/api/auth/signup", json=body).status_code for _ in range(21)]
    assert statuses == [400] * 20 + [429]


def test_common_passwords_are_refused(new_client):
    response = new_client().post("/api/auth/signup", json=signup_body(password="Password123"))
    assert response.json()["error"]["code"] == "WEAK_PASSWORD"


@pytest.mark.parametrize("path", ["/api/cart/", "/api/orderz"])
def test_unknown_routes_use_the_same_error_format(new_client, path):
    response = new_client().get(path)
    assert (response.status_code, response.json()["error"]["code"]) == (404, "NOT_FOUND")


def test_unexpected_errors_hide_their_details(monkeypatch):
    from backend.main import app

    def crash(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr("backend.services.accounts.enforce_rate_limit", crash)
    client = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    response = client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"})
    assert (response.status_code, response.json()["error"]["code"]) == (500, "SERVER_ERROR")
    assert "secret detail" not in response.text


def test_vegan_is_not_a_profile_diet(new_client):
    assert new_client().post("/api/auth/signup", json=signup_body(diet="vegan")).status_code == 422


def test_token_limit_holds_for_simultaneous_requests(sign_up):
    client = sign_up()
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda _: client.post("/api/tokens", json={}), range(16)))
    assert sorted(response.status_code for response in responses) == [201] * 10 + [409] * 6


def test_expired_tokens_are_removed_when_a_new_one_is_made(sign_up, db):
    client = sign_up()
    old_id = client.post("/api/tokens", json={}).json()["id"]
    past = utc_now() - timedelta(seconds=1)
    db.execute(update(AccessToken).where(AccessToken.id == old_id).values(expires_at=past))
    db.commit()
    new_id = client.post("/api/tokens", json={}).json()["id"]
    assert [token["id"] for token in client.get("/api/tokens").json()] == [new_id]


def test_token_lookup_gives_its_connection_back(sign_up, db):
    token = sign_up().cookies["twiggy_session"]
    assert find_user_by_token(db, token, ("session",)).address.city == "Bengaluru"
    assert not db.in_transaction()


def test_demo_logins_from_the_readme_work(new_client):
    login = {"email": DEMO_USERS[0][0], "password": DEMO_PASSWORD}
    assert new_client().post("/api/auth/login", json=login).status_code == 200


def test_a_demo_login_starts_with_a_clean_cart(new_client):
    login = {"email": DEMO_USERS[0][0], "password": DEMO_PASSWORD}
    first_visitor, next_visitor = new_client(), new_client()
    first_visitor.post("/api/auth/login", json=login)
    first_visitor.post("/api/cart/items", json={"dish_id": "D0001", "exclude_allergens": ["soy"]})
    next_visitor.post("/api/auth/login", json=login)
    cart = next_visitor.get("/api/cart").json()
    assert (cart["items"], cart["applied_allergens"]) == ([], ["peanut"])


def test_the_public_demo_password_cannot_be_changed(new_client):
    client = new_client()
    email = DEMO_USERS[0][0]
    client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    refused = change_password(client, DEMO_PASSWORD, "a-brand-new-one")
    assert refused.json()["error"]["code"] == "DEMO_ACCOUNT"


def test_demo_accounts_cannot_be_changed(new_client):
    assert {user[0] for user in DEMO_USERS} == DEMO_EMAILS
    client = new_client()
    client.post("/api/auth/login", json={"email": DEMO_USERS[0][0], "password": DEMO_PASSWORD})
    response = client.patch("/api/me", json={"allergens": []})
    assert (response.status_code, response.json()["error"]["code"]) == (403, "DEMO_ACCOUNT")
    assert client.get("/api/me").json()["allergens"] == ["peanut"]


def test_demo_visitors_cannot_revoke_each_others_tokens(new_client, monkeypatch, db):
    monkeypatch.setattr("backend.api.accounts.client_ip", lambda request: f"ip-{uuid4()}")
    client = new_client()
    client.post("/api/auth/login", json={"email": DEMO_USERS[1][0], "password": DEMO_PASSWORD})
    created = [client.post("/api/tokens", json={}).json() for _ in range(MAX_MCP_TOKENS + 1)]
    headers = {"Authorization": f"Bearer {created[0]['token']}"}
    assert new_client().get("/api/cart", headers=headers).status_code == 200
    assert client.delete(f"/api/tokens/{created[-1]['id']}").status_code == 403
    assert len(client.get("/api/tokens").json()) == MAX_MCP_TOKENS
    db.execute(delete(AccessToken).where(AccessToken.id.in_([token["id"] for token in created])))
    db.commit()


def test_one_address_can_only_make_a_few_demo_tokens(db, still_clock):
    ip = f"ip-{uuid4()}"
    demo, other = User(email=DEMO_USERS[1][0]), User(email="someone@example.com")
    for _ in range(20):
        limit_demo_tokens(db, demo, ip)
    with pytest.raises(TwiggyError):
        limit_demo_tokens(db, demo, ip)
    limit_demo_tokens(db, other, ip)


def test_wrong_passwords_cannot_lock_a_demo_account(new_client, monkeypatch):
    monkeypatch.setattr("backend.services.accounts.FAILED_LOGINS_PER_HOUR", 0)
    monkeypatch.setattr("backend.api.accounts.client_ip", lambda request: f"ip-{uuid4()}")
    login = {"email": DEMO_USERS[0][0], "password": DEMO_PASSWORD}
    guess = new_client().post("/api/auth/login", json=login | {"password": "guess"})
    assert guess.status_code == 401
    assert new_client().post("/api/auth/login", json=login).status_code == 200


def test_home_page_serves_the_web_app_or_the_docs(new_client, monkeypatch, tmp_path):
    client = new_client()
    page = tmp_path / "index.html"
    monkeypatch.setattr("backend.main.WEB_PAGE", page)
    assert client.get("/", follow_redirects=False).headers["location"] == "/docs"
    page.write_text("<p>Twiggy</p>")
    response = client.get("/")
    assert response.text == "<p>Twiggy</p>"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    # The page holds nothing about a user, so one copy may serve everyone.
    assert "max-age" in response.headers["vercel-cdn-cache-control"]
    assert "vercel-cdn-cache-control" not in client.get("/api/health").headers


def test_api_docs_show_both_logins_and_the_error_format(new_client):
    client = new_client()
    docs = client.get("/openapi.json").json()
    schemes = {scheme["type"] for scheme in docs["components"]["securitySchemes"].values()}
    assert schemes == {"apiKey", "http"}
    assert "ErrorOutput" in str(docs["paths"]["/api/cart/items"]["post"]["responses"]["409"])


def test_a_missing_database_url_is_explained():
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        sqlalchemy_url("")


def test_ip_header_is_ignored_when_not_on_vercel(monkeypatch):
    from starlette.requests import Request

    from backend.api import dependencies

    scope = {"type": "http", "client": ("10.0.0.1", 1), "headers": [(b"x-real-ip", b"fake")]}
    monkeypatch.setattr(dependencies, "get_settings", lambda: SimpleNamespace(is_deployed=False))
    assert dependencies.client_ip(Request(scope)) == "10.0.0.1"


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_impossible_coordinates_are_rejected(new_client, value):
    address = f'{{"line": "x", "city": "Pune", "lat": {value}, "lng": 73.8}}'
    json_text = json.dumps(signup_body()).rsplit(', "address"', 1)[0] + f', "address": {address}}}'
    headers = {"content-type": "application/json"}
    response = new_client().post("/api/auth/signup", content=json_text, headers=headers)
    assert response.status_code == 422


@pytest.mark.parametrize("half_a_pin", [{"lat": 12.97}, {"lng": 77.59}])
def test_half_a_map_location_is_rejected(sign_up, half_a_pin):
    address = {"line": "2 New Street", "city": "Bengaluru", **half_a_pin}
    assert sign_up().patch("/api/me", json={"address": address}).status_code == 422


def test_validation_errors_never_repeat_the_password(new_client):
    response = new_client().post("/api/auth/signup", json=signup_body(password="hunter2"))
    assert response.status_code == 422
    assert "hunter2" not in response.text


def test_nul_characters_never_crash_the_server(sign_up, new_client):
    assert new_client().post("/api/auth/signup", json=signup_body(name="a\x00")).status_code == 422
    broken_unicode = json.dumps(signup_body(name="a\ud800"))
    headers = {"content-type": "application/json"}
    response = new_client().post("/api/auth/signup", content=broken_unicode, headers=headers)
    assert response.status_code == 422
    client = sign_up()
    responses = [
        client.get("/api/restaurants", params={"cuisine": "\x00"}),
        client.get("/api/restaurants/%00/menu"),
        client.get("/api/orders/%00"),
        client.put("/api/cart/items/%00", json={"quantity": 1}),
        client.post("/api/cart/items", json={"dish_id": "\x00"}),
        client.post("/api/orders", json={"confirmation_id": "\x00"}),
        client.delete("/api/tokens/%00"),
    ]
    assert [response.status_code for response in responses] == [422] * 7


@pytest.mark.parametrize("field", ["name", "line"])
def test_a_blank_name_or_address_is_refused(sign_up, field):
    client = sign_up()
    address = {"line": "   ", "city": "Pune"}
    changes = {"name": "   "} if field == "name" else {"address": address}
    assert client.patch("/api/me", json=changes).status_code == 422
