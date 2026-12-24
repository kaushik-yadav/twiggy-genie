from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from backend.models import AccessToken, Order, RateLimit, User, utc_now
from backend.services.accounts import EVAL_USER_LIFETIME, delete_old_eval_users, hash_token
from backend.services.rate_limit import current_window
from tests.test_cart import CHICKEN_DISH, VEG_DISH, add, error_code

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}


def request_token(client, **changes):
    return client.post("/api/eval/token", json=PROFILE | changes)


def use_token(new_client, token):
    client = new_client()
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def find_user(db, token):
    statement = select(User).join(AccessToken).where(AccessToken.token_hash == hash_token(token))
    return db.scalar(statement)


def test_response_matches_the_brief(new_client):
    response = request_token(new_client())
    assert response.status_code == 200
    assert list(response.json()) == ["token"]


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_the_user_gets_the_requested_profile(new_client, db, diet):
    body = {"diet": diet, "allergens": ["Tree nuts", "soy"], "city": "Pune", "budget": 750}
    token = request_token(new_client(), **body).json()["token"]
    user = find_user(db, token)
    assert (user.diet, user.budget, user.address.city) == (diet, 750, "Pune")
    assert user.allergens == ["soy", "tree_nut"]


def test_allergens_and_budget_are_optional(new_client, db):
    response = new_client().post("/api/eval/token", json={"diet": "veg", "city": "Delhi"})
    user = find_user(db, response.json()["token"])
    assert (user.allergens, user.budget) == ([], None)


def test_null_allergens_and_old_city_names_are_accepted(new_client, db):
    token = request_token(new_client(), allergens=None, city="Madras").json()["token"]
    user = find_user(db, token)
    assert (user.allergens, user.address.city) == ([], "Chennai")


def test_allergens_as_text_and_extra_fields_are_accepted(new_client, db):
    token = request_token(new_client(), allergens="peanut", name="Test").json()["token"]
    assert find_user(db, token).allergens == ["peanut"]
    long_text = "peanut, tree nut, dairy, gluten, soy, egg, shellfish"
    token = request_token(new_client(), allergens=long_text).json()["token"]
    assert len(find_user(db, token).allergens) == 7


def test_each_token_is_a_separate_user(new_client):
    first, second = (request_token(new_client()).json()["token"] for _ in range(2))
    add(use_token(new_client, first), VEG_DISH)
    assert use_token(new_client, second).get("/api/cart").json()["items"] == []


def test_the_profile_is_enforced(new_client):
    client = use_token(new_client, request_token(new_client()).json()["token"])
    assert error_code(add(client, CHICKEN_DISH)) == "DIET_CONFLICT"


def test_the_token_cannot_open_account_settings(new_client):
    client = use_token(new_client, request_token(new_client()).json()["token"])
    assert client.get("/api/me").status_code == 401


@pytest.mark.parametrize(
    "changes",
    [
        {"diet": "vegan"},
        {"diet": ""},
        {"city": "London"},
        {"budget": 0},
        {"budget": -5},
        {"allergies": ["peanut"]},
        {"alergens": ["peanut"]},
        {"exclude_allergens": ["peanut"]},
        {"intolerances": ["peanut"]},
    ],
)
def test_bad_profiles_are_refused(new_client, changes):
    response = request_token(new_client(), **changes)
    assert (response.status_code, error_code(response)) == (422, "INVALID_INPUT")


def test_requests_are_limited_per_ip(new_client, db):
    client = new_client()
    key = f"eval-token:{client.headers['x-real-ip']}"
    db.add(RateLimit(key=key, window_start=current_window(3600), count=300))
    db.commit()
    assert request_token(client).status_code == 429
    assert request_token(new_client()).status_code == 200


def test_old_eval_users_are_deleted_with_their_orders(new_client, sign_up, db):
    token = request_token(new_client()).json()["token"]
    client = use_token(new_client, token)
    add(client, VEG_DISH)
    confirmation_id = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    client.post("/api/orders", json={"confirmation_id": confirmation_id})
    old_user_id = find_user(db, token).id
    real_user_id = sign_up().get("/api/me").json()["id"]
    long_ago = utc_now() - EVAL_USER_LIFETIME - timedelta(hours=1)
    both = [old_user_id, real_user_id]
    db.execute(update(User).where(User.id.in_(both)).values(created_at=long_ago))
    db.commit()

    delete_old_eval_users(db)
    db.commit()
    assert list(db.scalars(select(User.id).where(User.id.in_(both)))) == [real_user_id]
    assert db.scalar(select(Order.id).where(Order.user_id == old_user_id)) is None
    assert client.get("/api/cart").status_code == 401


def test_an_eval_user_has_no_password(new_client, db):
    user = find_user(db, request_token(new_client()).json()["token"])
    body = {"email": user.email, "password": str(uuid4())}
    assert new_client().post("/api/auth/login", json=body).status_code == 401
