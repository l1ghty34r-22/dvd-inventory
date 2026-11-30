import base64
import email
import importlib.util
from pathlib import Path

import httpx
import pytest

from app import mailer
from app.config import settings


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code, self._payload, self.text = status_code, payload or {}, text

    @property
    def is_error(self):
        return self.status_code >= 400

    def json(self):
        return self._payload


@pytest.fixture
def gmail(monkeypatch):
    calls = []
    replies = {
        mailer.GOOGLE_TOKEN_URL: FakeResponse(
            200, {"access_token": "ya29.test", "expires_in": 3599}
        ),
        mailer.GMAIL_SEND_URL: FakeResponse(200, {"id": "msg1"}),
    }

    def fake_post(url, headers=None, json=None, data=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": json, "data": data})
        return replies[url]

    monkeypatch.setattr(mailer.httpx, "post", fake_post)
    monkeypatch.setattr(settings, "gmail_client_id", "id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "gmail_client_secret", "secret")
    monkeypatch.setattr(settings, "gmail_refresh_token", "1//refresh")
    monkeypatch.setattr(settings, "brevo_api_key", "also-set")  # Gmail wins
    monkeypatch.setattr(settings, "mail_from", "NeverDisc <me@gmail.com>")
    mailer._gmail_token.clear()
    return calls, replies


def test_gmail_sends_a_signed_in_message(gmail):
    calls, _ = gmail
    assert mailer.method() == "gmail"
    mailer.send_email("you@example.com", "Reset your password", "plain", "<p>html</p>")
    token_call, send_call = calls
    assert token_call["data"]["grant_type"] == "refresh_token"
    assert token_call["data"]["refresh_token"] == "1//refresh"
    assert send_call["headers"]["Authorization"] == "Bearer ya29.test"

    message = email.message_from_bytes(base64.urlsafe_b64decode(send_call["json"]["raw"]))
    assert message["To"] == "you@example.com"
    assert message["From"] == "NeverDisc <me@gmail.com>"
    assert message["Subject"] == "Reset your password"
    assert message.is_multipart()


def test_gmail_reuses_the_access_token(gmail):
    calls, _ = gmail
    mailer.send_email("a@example.com", "One", "x")
    mailer.send_email("b@example.com", "Two", "x")
    assert [c["url"] for c in calls].count(mailer.GOOGLE_TOKEN_URL) == 1


def test_gmail_without_mail_from_lets_gmail_fill_it(gmail, monkeypatch):
    calls, _ = gmail
    monkeypatch.setattr(settings, "mail_from", "")
    mailer.send_email("you@example.com", "Hi", "x")
    message = email.message_from_bytes(base64.urlsafe_b64decode(calls[-1]["json"]["raw"]))
    assert message["From"] is None


def test_revoked_refresh_token_explains_what_to_do(gmail):
    _, replies = gmail
    replies[mailer.GOOGLE_TOKEN_URL] = FakeResponse(400, text='{"error": "invalid_grant"}')
    with pytest.raises(mailer.MailSendError, match="gmail_token.py"):
        mailer.send_email("you@example.com", "Hi", "x")


def test_gmail_send_error_is_reported(gmail):
    _, replies = gmail
    replies[mailer.GMAIL_SEND_URL] = FakeResponse(403, text="insufficientPermissions")
    with pytest.raises(mailer.MailSendError, match="403"):
        mailer.send_email("you@example.com", "Hi", "x")


def test_token_script_catches_googles_redirect():
    """The helper's local listener receives the code Google sends back, and checks `state`."""
    path = Path(__file__).parent.parent / "scripts" / "gmail_token.py"
    spec = importlib.util.spec_from_file_location("gmail_token", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)

    result, server, thread = script.wait_for_code("expected-state")
    redirect = result["redirect_uri"]
    assert redirect.startswith("http://127.0.0.1:")
    reply = httpx.get(redirect, params={"state": "expected-state", "code": "4/abc"})
    thread.join(timeout=5)
    server.server_close()
    assert reply.status_code == 200 and "Done" in reply.text
    assert result["code"] == "4/abc"

    result, server, thread = script.wait_for_code("expected-state")
    reply = httpx.get(result["redirect_uri"], params={"state": "forged", "code": "4/abc"})
    thread.join(timeout=5)
    server.server_close()
    assert reply.status_code == 400 and "code" not in result
