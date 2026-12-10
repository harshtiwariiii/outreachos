import pytest

from app.core import auth
from app.core.config import Settings, settings


@pytest.fixture()
def locked(monkeypatch):
    monkeypatch.setattr(settings, "app_password", "s3cret-demo")
    monkeypatch.setattr(auth.time, "sleep", lambda _s: None)
    auth._failures.clear()
    yield
    auth._failures.clear()


def _login(client, password):
    return client.post("/api/auth/login", json={"password": password})


def test_open_when_no_password(client):
    assert client.get("/api/auth/status").json() == {"required": False, "user_accounts": False}
    assert client.get("/api/accounts").status_code == 200


def test_routes_require_token_when_password_set(client, locked):
    assert client.get("/api/auth/status").json() == {"required": True, "user_accounts": False}
    assert client.get("/health").status_code == 200  # stays public for uptime checks
    for path in ["/api/accounts", "/api/dashboard", "/api/system/status", "/api/outreach/emails"]:
        assert client.get(path).status_code == 401, path
    assert client.post("/api/system/seed").status_code == 401

    assert _login(client, "wrong").status_code == 401
    resp = _login(client, "s3cret-demo")
    assert resp.status_code == 200
    headers = {"Authorization": f"Bearer {resp.json()['token']}"}
    assert client.get("/api/accounts", headers=headers).status_code == 200
    assert client.post("/api/accounts", json={"name": "X"}, headers=headers).status_code == 201


def test_forged_and_expired_tokens_are_rejected(client, locked, monkeypatch):
    token, _ = auth.issue_token()
    payload, _, sig = token.partition(".")
    tampered = auth._b64(b'{"exp": 9999999999}') + "." + sig
    for bad in [tampered, "garbage", "", f"{payload}."]:
        r = client.get("/api/accounts", headers={"Authorization": f"Bearer {bad}"})
        assert r.status_code == 401

    monkeypatch.setattr(settings, "token_ttl_hours", -1)
    expired, _ = auth.issue_token()
    assert not auth.verify_token(expired)

    # changing the password invalidates existing tokens
    monkeypatch.setattr(settings, "token_ttl_hours", 1)
    old, _ = auth.issue_token()
    monkeypatch.setattr(settings, "app_password", "rotated")
    assert not auth.verify_token(old)


def test_login_is_rate_limited(client, locked):
    for _ in range(auth.MAX_FAILURES):
        assert _login(client, "nope").status_code == 401
    assert _login(client, "s3cret-demo").status_code == 429


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("postgres://u:p@host/db?sslmode=require", "postgresql+psycopg://u:p@host/db?sslmode=require"),
        ("postgresql://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("sqlite:///./x.db", "sqlite:///./x.db"),
    ],
)
def test_database_url_normalisation(raw, expected):
    assert Settings(database_url=raw).sqlalchemy_url == expected
