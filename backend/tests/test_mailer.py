import pytest

from app import mailer
from app.config import settings


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self, host, port, **kwargs):
        self.host, self.port, self.calls = host, port, []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def send_message(self, message):
        self.calls.append(("send", message["To"], message["From"], message["Subject"]))
        self.message = message


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.instances = []
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_username", "mailer@example.com")
    monkeypatch.setattr(settings, "smtp_password", "app-password")
    monkeypatch.setattr(settings, "mail_from", "NeverDisc <no-reply@example.com>")
    return FakeSMTP


def test_sends_with_starttls_on_587(smtp, monkeypatch):
    monkeypatch.setattr(settings, "smtp_port", 587)
    mailer.send_email("you@example.com", "Hi", "plain", "<p>html</p>")
    (conn,) = smtp.instances
    assert (conn.host, conn.port) == ("smtp.example.com", 587)
    assert conn.calls == [
        "starttls",
        ("login", "mailer@example.com", "app-password"),
        ("send", "you@example.com", "NeverDisc <no-reply@example.com>", "Hi"),
    ]
    assert conn.message.get_body(("html",)).get_content().strip() == "<p>html</p>"


def test_port_465_uses_ssl_without_starttls(smtp, monkeypatch):
    monkeypatch.setattr(settings, "smtp_port", 465)
    mailer.send_email("you@example.com", "Hi", "plain")
    assert "starttls" not in smtp.instances[0].calls


def test_without_smtp_dev_prints_and_production_refuses(monkeypatch, capsys):
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "app_env", "development")
    mailer.send_email("you@example.com", "Hi", "the link")
    assert "the link" in capsys.readouterr().out
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(mailer.MailNotConfiguredError):
        mailer.send_email("you@example.com", "Hi", "the link")


class FakeResponse:
    def __init__(self, status_code=201, text="{}"):
        self.status_code, self.text = status_code, text

    @property
    def is_error(self):
        return self.status_code >= 400


@pytest.fixture
def web_api(monkeypatch):
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": json})
        return calls_response[0]

    calls_response = [FakeResponse()]
    monkeypatch.setattr(mailer.httpx, "post", fake_post)
    monkeypatch.setattr(settings, "smtp_host", "smtp.gmail.com")  # web APIs win over SMTP
    monkeypatch.setattr(settings, "mail_from", "NeverDisc <me@gmail.com>")
    return calls, calls_response


def test_brevo_api(web_api, monkeypatch):
    calls, _ = web_api
    monkeypatch.setattr(settings, "brevo_api_key", "xkeysib-test")
    assert mailer.method() == "brevo"
    mailer.send_email("you@example.com", "Reset", "plain", "<p>html</p>")
    (call,) = calls
    assert call["url"] == mailer.BREVO_URL
    assert call["headers"]["api-key"] == "xkeysib-test"
    assert call["json"] == {
        "sender": {"name": "NeverDisc", "email": "me@gmail.com"},
        "to": [{"email": "you@example.com"}],
        "subject": "Reset",
        "textContent": "plain",
        "htmlContent": "<p>html</p>",
    }


def test_resend_api(web_api, monkeypatch):
    calls, _ = web_api
    monkeypatch.setattr(settings, "brevo_api_key", "")
    monkeypatch.setattr(settings, "resend_api_key", "re_test")
    assert mailer.method() == "resend"
    mailer.send_email("you@example.com", "Reset", "plain")
    (call,) = calls
    assert call["url"] == mailer.RESEND_URL
    assert call["headers"]["Authorization"] == "Bearer re_test"
    assert call["json"]["from"] == "NeverDisc <me@gmail.com>"
    assert call["json"]["to"] == ["you@example.com"]


def test_web_api_error_is_reported(web_api, monkeypatch):
    _, response = web_api
    monkeypatch.setattr(settings, "brevo_api_key", "bad-key")
    response[0] = FakeResponse(401, '{"message":"Key not found"}')
    with pytest.raises(mailer.MailSendError, match="401.*Key not found"):
        mailer.send_email("you@example.com", "Reset", "plain")
