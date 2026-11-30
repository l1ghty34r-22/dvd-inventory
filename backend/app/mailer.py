"""Sending email, by whichever method is set up (first match wins):

1. GMAIL_REFRESH_TOKEN (+ GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET) - the Gmail API (HTTPS), sending
                    as your own Gmail account, signed by Google. Works on hosts that block mail
                    ports, like Render's free plan. Get the token with scripts/gmail_token.py.
2. BREVO_API_KEY  - Brevo's web API (HTTPS). Needs a sender domain that passes DKIM/DMARC.
3. RESEND_API_KEY - Resend's web API (HTTPS). Needs a domain verified with Resend.
4. SMTP_HOST      - plain SMTP (any provider), for hosts that allow outgoing mail ports.

With none of them, development prints each email to the log instead of sending it.
MAIL_FROM is the sender, e.g. "NeverDisc <you@gmail.com>".
"""

import base64
import logging
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from email.utils import parseaddr

import httpx

from app.config import settings

log = logging.getLogger("neverdisc.mail")

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
BREVO_URL = "https://api.brevo.com/v3/smtp/email"
RESEND_URL = "https://api.resend.com/emails"


class MailNotConfiguredError(Exception):
    """No way to send email is set up."""


class MailSendError(Exception):
    """The email service refused or failed to send the email."""


def method() -> str | None:
    if settings.gmail_refresh_token and settings.gmail_client_id:
        return "gmail"
    if settings.brevo_api_key:
        return "brevo"
    if settings.resend_api_key:
        return "resend"
    if settings.smtp_host:
        return "smtp"
    return None


def is_configured() -> bool:
    return method() is not None


def _sender() -> tuple[str, str]:
    """(name, address) from MAIL_FROM, falling back to the SMTP username."""
    name, address = parseaddr(settings.mail_from or settings.smtp_username)
    return name or "NeverDisc", address


def send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
    how = method()
    if how is None:
        if settings.app_env == "production":
            raise MailNotConfiguredError("Email sending is not set up")
        # Development: show the email in the server log so the flow can be tried out.
        log.warning("Email not sent (no email service set up). To: %s | Subject: %s", to, subject)
        print(f"\n--- email to {to}: {subject} ---\n{text}\n--- end of email ---\n", flush=True)
        return
    if how == "gmail":
        _send_gmail(to, subject, text, html)
    elif how == "brevo":
        _send_brevo(to, subject, text, html)
    elif how == "resend":
        _send_resend(to, subject, text, html)
    else:
        _send_smtp(to, subject, text, html)
    log.info("Sent email %r via %s", subject, how)


def _post(url: str, headers: dict[str, str], payload: dict) -> None:
    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=20)
    except httpx.HTTPError as exc:
        raise MailSendError(f"Could not reach the email service: {exc}") from exc
    if response.is_error:
        # The service says why (bad key, sender not verified...); keep it for the log.
        raise MailSendError(f"Email service answered {response.status_code}: {response.text[:300]}")


# A Gmail access token lasts about an hour; keep it and reuse it until shortly before then.
_gmail_token: dict[str, float | str] = {}
_gmail_lock = threading.Lock()


def _gmail_access_token() -> str:
    with _gmail_lock:
        if _gmail_token and float(_gmail_token["expires_at"]) > time.time():
            return str(_gmail_token["value"])
        try:
            response = httpx.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.gmail_client_id,
                    "client_secret": settings.gmail_client_secret,
                    "refresh_token": settings.gmail_refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=20,
            )
        except httpx.HTTPError as exc:
            raise MailSendError(f"Could not reach Google: {exc}") from exc
        if response.is_error:
            hint = ""
            if "invalid_grant" in response.text:
                hint = (
                    " The refresh token was revoked or expired (changing your Google password, or"
                    " a consent screen still in Testing, does this). Make a new one with"
                    " scripts/gmail_token.py."
                )
            raise MailSendError(f"Google refused the token ({response.status_code}).{hint}")
        body = response.json()
        _gmail_token["value"] = body["access_token"]
        _gmail_token["expires_at"] = time.time() + int(body.get("expires_in", 3600)) - 60
        return str(_gmail_token["value"])


def _send_gmail(to: str, subject: str, text: str, html: str | None) -> None:
    message = EmailMessage()
    # Gmail only sends as the account that granted access (or its aliases). With no MAIL_FROM,
    # Gmail fills in that account itself.
    if settings.mail_from:
        message["From"] = settings.mail_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    _post(GMAIL_SEND_URL, {"Authorization": f"Bearer {_gmail_access_token()}"}, {"raw": raw})


def _send_brevo(to: str, subject: str, text: str, html: str | None) -> None:
    name, address = _sender()
    if not address:
        raise MailSendError("Set MAIL_FROM to the sender address verified in Brevo")
    payload = {
        "sender": {"name": name, "email": address},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
    }
    if html:
        payload["htmlContent"] = html
    _post(BREVO_URL, {"api-key": settings.brevo_api_key, "accept": "application/json"}, payload)


def _send_resend(to: str, subject: str, text: str, html: str | None) -> None:
    name, address = _sender()
    if not address:
        raise MailSendError("Set MAIL_FROM to an address on your domain verified in Resend")
    payload = {"from": f"{name} <{address}>", "to": [to], "subject": subject, "text": text}
    if html:
        payload["html"] = html
    _post(RESEND_URL, {"Authorization": f"Bearer {settings.resend_api_key}"}, payload)


def _send_smtp(to: str, subject: str, text: str, html: str | None) -> None:
    message = EmailMessage()
    message["From"] = settings.mail_from or settings.smtp_username
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    if settings.smtp_port == 465:
        # Port 465: TLS from the start.
        with smtplib.SMTP_SSL(settings.smtp_host, 465, context=context, timeout=20) as smtp:
            _login_and_send(smtp, message)
    else:
        # Port 587 (or 25): plain connection upgraded with STARTTLS.
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            smtp.starttls(context=context)
            _login_and_send(smtp, message)


def _login_and_send(smtp: smtplib.SMTP, message: EmailMessage) -> None:
    if settings.smtp_username:
        smtp.login(settings.smtp_username, settings.smtp_password)
    smtp.send_message(message)
