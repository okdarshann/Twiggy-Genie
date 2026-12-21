import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import create_access_token
from app.models import User

ACCOUNT = {"email": "Person@Example.com", "password": "correct-horse-9", "display_name": "P"}
ADDRESS = {"label": "Home", "recipient_name": "P", "phone_number": "+91 90000 00000",
           "address_line_1": "1 Test Road", "city": "Ahmedabad", "state": "Gujarat",
           "postal_code": "380001"}
EVAL = {"diet": "veg", "allergens": ["peanuts"], "city": "Ahmedabad", "budget": 500}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def signup(client, **changes) -> dict[str, str]:
    account = ACCOUNT | changes
    assert client.post("/api/auth/register", json=account).status_code == 201
    response = client.post("/api/auth/login", json={k: account[k] for k in ("email", "password")})
    assert response.status_code == 200 and response.json()["token_type"] == "bearer"
    return bearer(response.json()["access_token"])


def test_register_login_me(client, session):
    headers = signup(client)
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["email"] == "person@example.com" and "password_hash" not in me
    stored = session.scalar(select(User))
    assert stored.password_hash.startswith("$argon2")
    duplicate = ACCOUNT | {"email": "person@example.com"}
    assert client.post("/api/auth/register", json=duplicate).status_code == 409
    wrong = {"email": ACCOUNT["email"], "password": "wrong-password"}
    assert client.post("/api/auth/login", json=wrong).status_code == 401
    stored.is_active = False
    session.commit()
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    right = {"email": ACCOUNT["email"], "password": ACCOUNT["password"]}
    assert client.post("/api/auth/login", json=right).status_code == 401


def test_validation_errors_do_not_echo_password(client):
    response = client.post("/api/auth/register", json=ACCOUNT | {"password": "short1"})
    assert response.status_code == 422 and "short1" not in response.text


def test_bad_tokens_are_rejected(client):
    signup(client)
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers=bearer("junk")).status_code == 401
    settings = get_settings()
    now = datetime.now(timezone.utc)
    claims = {"sub": str(uuid.uuid4()), "iss": settings.jwt_issuer,
              "aud": settings.jwt_audience, "iat": now, "exp": now + timedelta(minutes=5)}
    key = settings.jwt_secret.get_secret_value()
    good = client.post("/api/eval/token", json=EVAL).json()["token"]
    header, payload, signature = good.split(".")
    bad = [
        create_access_token(uuid.UUID(claims["sub"]), -1),
        f"{header}.{payload}.{'A' if signature[0] != 'A' else 'B'}{signature[1:]}",
        jwt.encode(claims | {"aud": "other"}, key, "HS256"),
        jwt.encode(claims | {"iss": "other"}, key, "HS256"),
        jwt.encode(claims, "another-secret-that-is-long-enough-000000", "HS256"),
        jwt.encode(claims, key, "HS256"),  # Valid signature, unknown user.
    ]
    for token in bad:
        assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_profile_and_address_isolation(client):
    first = signup(client)
    second = signup(client, email="other@example.com")
    patched = client.patch("/api/profile", headers=first, json={
        "diet": "jain", "allergens": [" Peanuts ", "peanuts"], "default_budget": "250.50"}).json()
    assert patched["allergens"] == ["peanuts"] and patched["default_budget"] == "250.50"
    assert client.get("/api/profile", headers=second).json()["diet"] is None
    assert client.patch("/api/profile", headers=first, json={"diet": None}).status_code == 422
    assert client.patch("/api/profile", headers=first,
                        json={"user_id": str(uuid.uuid4())}).status_code == 422

    home = client.post("/api/addresses", headers=first,
                       json=ADDRESS | {"is_default": True}).json()
    work = client.post("/api/addresses", headers=first, json=ADDRESS | {"label": "Work"}).json()
    url = f"/api/addresses/{work['id']}"
    assert client.patch(url, headers=first, json={"is_default": True}).json()["is_default"]
    defaults = {a["id"]: a["is_default"] for a in
                client.get("/api/addresses", headers=first).json()}
    assert defaults == {home["id"]: False, work["id"]: True}

    assert client.get("/api/addresses", headers=second).json() == []
    assert client.patch(url, headers=second, json={"label": "x"}).status_code == 404
    assert client.delete(url, headers=second).status_code == 404
    assert client.delete(url, headers=first).status_code == 204


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_eval_token(client, session, diet):
    body = EVAL | {"diet": diet}
    first, second = [client.post("/api/eval/token", json=body) for _ in range(2)]
    assert first.status_code == second.status_code == 200
    assert set(first.json()) == {"token"} and first.json() != second.json()
    ids = {client.get("/api/auth/me", headers=bearer(r.json()["token"])).json()["id"]
           for r in (first, second)}
    assert len(ids) == 2
    profile = client.get("/api/profile", headers=bearer(first.json()["token"])).json()
    assert (profile["diet"], profile["allergens"], profile["default_budget"]) == (
        diet, ["peanuts"], "500.00")


@pytest.mark.parametrize("body", [
    EVAL | {"diet": "vegan"}, EVAL | {"budget": 0}, EVAL | {"budget": -1},
    EVAL | {"budget": "abc"}, EVAL | {"budget": True}, EVAL | {"allergens": "peanuts"},
    *[{k: v for k, v in EVAL.items() if k != missing} for missing in EVAL],
])
def test_eval_token_rejects_invalid(client, session, body):
    assert client.post("/api/eval/token", json=body).status_code == 422
    assert session.scalar(select(User)) is None
