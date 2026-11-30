from datetime import timedelta

import pytest
from sqlalchemy import create_engine, text

from app import mailer, two_factor
from app.config import settings
from app.database import upgrade_schema
from app.routers import account
from tests.conftest import register_and_login

PASSWORD = "s3cret-pass"


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    def capture(to, subject, text, html=None):
        sent.append({"to": to, "subject": subject, "text": text})

    monkeypatch.setattr(mailer, "send_email", capture)
    monkeypatch.setattr(settings, "app_url", "https://neverdisc.example")
    return sent


def token_in(email):
    link = next(w for w in email["text"].split() if w.startswith("https://"))
    assert link.startswith("https://neverdisc.example/verify-email?token=")
    return link.split("token=")[1]


def login(client, email, password=PASSWORD):
    return client.post("/api/auth/login", data={"username": email, "password": password})


def register(client, email):
    return client.post("/api/auth/register", json={"email": email, "password": PASSWORD})


def verify(client, token):
    return client.post("/api/auth/verify-email", json={"token": token})


# --- confirming the email at sign-up ---------------------------------------------------------


def test_sign_up_needs_the_email_confirmed(client, outbox):
    created = register(client, "New@Example.com")
    assert created.status_code == 201
    assert created.json()["email_verified"] is False
    assert outbox[0]["to"] == "new@example.com"
    assert outbox[0]["subject"] == "Confirm your NeverDisc email"

    blocked = login(client, "new@example.com")
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "Please confirm your email first"
    # The password is still checked first.
    assert login(client, "new@example.com", "wrong-pass").status_code == 401

    confirmed = verify(client, token_in(outbox[0]))
    assert confirmed.status_code == 200
    headers = {"Authorization": f"Bearer {confirmed.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=headers).json()["email_verified"] is True
    assert login(client, "new@example.com").status_code == 200
    # The link works only once.
    assert verify(client, token_in(outbox[0])).status_code == 400


def test_resend_confirmation(client, outbox):
    register(client, "new@example.com")
    # Right after signing up (within the minute): no second email.
    first = client.post("/api/auth/resend-verification", json={"email": "new@example.com"})
    assert first.status_code == 200
    assert len(outbox) == 1
    # Unknown emails get the same answer and nothing is sent.
    unknown = client.post("/api/auth/resend-verification", json={"email": "nobody@example.com"})
    assert unknown.json() == first.json()
    assert len(outbox) == 1


def test_resend_after_a_minute(client, outbox, monkeypatch):
    register(client, "new@example.com")
    monkeypatch.setattr(account, "RESEND_AFTER", timedelta(0))
    client.post("/api/auth/resend-verification", json={"email": "new@example.com"})
    assert len(outbox) == 2
    assert verify(client, token_in(outbox[1])).status_code == 200


def test_sign_up_refused_when_email_is_not_set_up(client, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "app_url", "https://neverdisc.example")
    for key in ("gmail_refresh_token", "brevo_api_key", "resend_api_key", "smtp_host"):
        monkeypatch.setattr(settings, key, "")
    assert register(client, "new@example.com").status_code == 503


# --- changing email --------------------------------------------------------------------------


def change_email(client, headers, new_email):
    return client.post(
        "/api/auth/email", json={"new_email": new_email, "password": PASSWORD}, headers=headers
    )


def test_change_email_waits_for_the_new_address(client, auth_headers, outbox):
    response = change_email(client, auth_headers, "New@Example.com")
    assert response.status_code == 200
    assert "new@example.com" in response.json()["message"]
    assert outbox[-1]["to"] == "new@example.com"
    assert outbox[-1]["subject"] == "Confirm your new NeverDisc email"
    # Nothing changes until the link is clicked.
    me = client.get("/api/auth/me", headers=auth_headers).json()
    assert me["email"] == "uros@example.com"

    assert verify(client, token_in(outbox[-1])).status_code == 200
    me = client.get("/api/auth/me", headers=auth_headers).json()
    assert me["email"] == "new@example.com"
    assert login(client, "new@example.com").status_code == 200
    assert login(client, "uros@example.com").status_code == 404


def test_change_email_to_the_same_one(client, auth_headers, outbox):
    assert change_email(client, auth_headers, "uros@example.com").status_code == 422


def test_change_email_taken_before_the_link_is_clicked(client, auth_headers, outbox):
    change_email(client, auth_headers, "late@example.com")
    token = token_in(outbox[-1])
    register_and_login(client, "late@example.com")
    assert verify(client, token).status_code == 409


# --- deleting the account --------------------------------------------------------------------


def delete(client, headers, password=PASSWORD, code=None):
    body = {"password": password}
    if code is not None:
        body["code"] = code
    return client.post("/api/auth/delete-account", json=body, headers=headers)


def test_delete_account(client, auth_headers):
    client.post("/api/inventory", json={"title": "Heat"}, headers=auth_headers)
    other = register_and_login(client, "other@example.com")
    client.post("/api/inventory", json={"title": "Alien"}, headers=other)

    assert delete(client, auth_headers, "nope-nope").status_code == 401
    assert delete(client, auth_headers).status_code == 204

    assert client.get("/api/auth/me", headers=auth_headers).status_code == 401
    assert login(client, "uros@example.com").status_code == 404
    # Other people's shelves are untouched.
    assert client.get("/api/inventory", headers=other).json()["total"] == 1
    # The email can be used to sign up again.
    register_and_login(client, "uros@example.com")


def test_delete_account_with_two_factor_needs_a_code(client, auth_headers, monkeypatch):
    setup = client.post("/api/auth/2fa/setup", json={"password": PASSWORD}, headers=auth_headers)
    secret = setup.json()["secret"]
    client.post(
        "/api/auth/2fa/enable", json={"code": two_factor.code_for(secret)}, headers=auth_headers
    )
    no_code = delete(client, auth_headers)
    assert no_code.status_code == 401
    assert "two-factor" in no_code.json()["detail"]

    later = two_factor.current_step() * 30 + 30
    monkeypatch.setattr(two_factor.time, "time", lambda: later)
    assert delete(client, auth_headers, code=two_factor.code_for(secret)).status_code == 204


def test_upgrade_counts_existing_accounts_as_confirmed(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255), "
                "password_hash VARCHAR(255), created_at DATETIME)"
            )
        )
        conn.execute(text("INSERT INTO users (email, password_hash) VALUES ('old@a.com', 'x')"))
    upgrade_schema(engine)
    with engine.begin() as conn:
        assert bool(conn.execute(text("SELECT email_verified FROM users")).scalar_one()) is True
