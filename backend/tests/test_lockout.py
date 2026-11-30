from datetime import timedelta

import pytest

from app import lockout, two_factor
from app.config import settings
from app.routers import password_reset

PASSWORD = "s3cret-pass"  # what register_and_login uses
EMAIL = "uros@example.com"


def login(client, password=PASSWORD, otp=None):
    data = {"username": EMAIL, "password": password}
    if otp is not None:
        data["otp"] = otp
    return client.post("/api/auth/login", data=data)


@pytest.fixture
def clock(monkeypatch):
    """Control the time the lock sees."""
    current = [lockout.now()]
    monkeypatch.setattr(lockout, "now", lambda: current[0])
    return current


def test_locks_after_five_wrong_passwords(client, auth_headers, clock):
    for _ in range(4):
        assert login(client, "wrong-password").status_code == 401
    fifth = login(client, "wrong-password")
    assert fifth.status_code == 429
    assert "locked for 15 minutes" in fifth.json()["detail"]

    # Even the right password is refused while locked.
    locked = login(client)
    assert locked.status_code == 429
    assert "Forgot password" in locked.json()["detail"]

    clock[0] += timedelta(minutes=10)
    assert "5 minutes" in login(client).json()["detail"]

    clock[0] += lockout.LOCK_DURATION
    assert login(client).status_code == 200


def test_a_good_login_resets_the_count(client, auth_headers, clock):
    for _ in range(4):
        login(client, "wrong-password")
    assert login(client).status_code == 200
    for _ in range(4):
        assert login(client, "wrong-password").status_code == 401
    assert login(client).status_code == 200


def test_wrong_two_factor_codes_count_too(client, auth_headers, clock):
    setup = client.post("/api/auth/2fa/setup", json={"password": PASSWORD}, headers=auth_headers)
    secret = setup.json()["secret"]
    client.post(
        "/api/auth/2fa/enable", json={"code": two_factor.code_for(secret)}, headers=auth_headers
    )
    # Leaving the code out isn't a wrong guess.
    for _ in range(6):
        assert login(client).json()["detail"] == "Two-factor code required"
    for _ in range(4):
        assert login(client, otp="000000").status_code == 401
    assert login(client, otp="000000").status_code == 429


def test_reset_by_email_unlocks(client, auth_headers, clock, monkeypatch):
    sent = []
    monkeypatch.setattr(
        password_reset.mailer, "send_email", lambda to, subject, text, html=None: sent.append(text)
    )
    monkeypatch.setattr(settings, "app_url", "https://neverdisc.example")
    for _ in range(5):
        login(client, "wrong-password")
    assert login(client).status_code == 429

    client.post("/api/auth/forgot-password", json={"email": EMAIL})
    token = sent[0].split("token=")[1].split()[0]
    assert (
        client.post(
            "/api/auth/reset-password", json={"token": token, "new_password": "fresh-pass-99"}
        ).status_code
        == 200
    )
    assert login(client, "fresh-pass-99").status_code == 200


def test_reset_cannot_reuse_the_current_password(client, auth_headers, monkeypatch):
    sent = []
    monkeypatch.setattr(
        password_reset.mailer, "send_email", lambda to, subject, text, html=None: sent.append(text)
    )
    monkeypatch.setattr(settings, "app_url", "https://neverdisc.example")
    client.post("/api/auth/forgot-password", json={"email": EMAIL})
    token = sent[0].split("token=")[1].split()[0]

    same = client.post("/api/auth/reset-password", json={"token": token, "new_password": PASSWORD})
    assert same.status_code == 422
    assert "can't be the same" in same.json()["detail"]
    # The link still works for a different password.
    assert (
        client.post(
            "/api/auth/reset-password", json={"token": token, "new_password": "fresh-pass-99"}
        ).status_code
        == 200
    )


def test_change_password_cannot_reuse_the_current_one(client, auth_headers):
    response = client.post(
        "/api/auth/password",
        json={"current_password": PASSWORD, "new_password": PASSWORD},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert "can't be the same" in response.json()["detail"]
    # Nothing changed: still logged in with the old token.
    assert client.get("/api/auth/me", headers=auth_headers).status_code == 200
