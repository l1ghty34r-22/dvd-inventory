"""Confirming email addresses, and deleting an account."""

import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select, update

from app import emails, mailer
from app.config import settings
from app.deps import CurrentUser, DbSession
from app.links import aware, hash_token, site_url
from app.models import EmailVerification, PasswordReset, PhotoScanJob, User
from app.ratelimit import per_ip, per_user
from app.schemas import DeleteAccount, Message, ResendVerification, Token, VerifyEmail
from app.security import create_access_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger("neverdisc.verify")

LINK_LIFETIME = timedelta(hours=24)
RESEND_AFTER = timedelta(minutes=1)
RESENT_MESSAGE = (
    "If that email has an account waiting to be confirmed, we've sent a new link. "
    "It works for 24 hours."
)


def require_mail() -> None:
    """In production, refuse to start something that needs an email we can't send."""
    if settings.app_env == "production" and not mailer.is_configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Emails aren't set up yet")


def _deliver(to: str, link: str, site: str, changing: bool) -> None:
    subject, text, html = emails.confirm_email(link, site, changing)
    try:
        mailer.send_email(to, subject, text, html)
    except Exception:  # noqa: BLE001 - a mail failure must not surface to the requester
        log.exception("Could not send the email confirmation")


def send_confirmation(
    db: DbSession,
    user: User,
    email: str,
    request: Request,
    background: BackgroundTasks,
    changing: bool = False,
) -> None:
    """Make a one-time link for `email` and email it (after the response). The caller commits."""
    site = site_url(request)
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    db.add(
        EmailVerification(
            user_id=user.id,
            email=email,
            token_hash=hash_token(token),
            created_at=now,
            expires_at=now + LINK_LIFETIME,
        )
    )
    background.add_task(_deliver, email, f"{site}/verify-email?token={token}", site, changing)


@router.post(
    "/verify-email", response_model=Token, dependencies=[Depends(per_ip("link-token", 30, 900))]
)
def verify_email(payload: VerifyEmail, db: DbSession) -> Token:
    """Confirm an address from the emailed link, and log in (the link proves who it is)."""
    row = db.scalar(
        select(EmailVerification).where(EmailVerification.token_hash == hash_token(payload.token))
    )
    now = datetime.now(UTC)
    if row is None or row.used_at is not None or aware(row.expires_at) < now:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "This link has expired or was already used. Ask for a new one.",
        )
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link is no longer valid.")

    if row.email != user.email:
        # Confirming a change of email: the new address becomes the account's email now.
        taken = db.scalar(select(User).where(User.email == row.email, User.id != user.id))
        if taken is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "That email is already used by another account"
            )
        user.email = row.email
    user.email_verified = True
    # This link and any others for the same address stop working.
    db.execute(
        update(EmailVerification)
        .where(EmailVerification.user_id == user.id, EmailVerification.used_at.is_(None))
        .values(used_at=now)
    )
    db.commit()
    return Token(access_token=create_access_token(user.id, user.token_version or 0))


@router.post(
    "/resend-verification",
    response_model=Message,
    dependencies=[Depends(per_ip("resend-verification", 10, 900))],
)
def resend_verification(
    payload: ResendVerification, request: Request, db: DbSession, background: BackgroundTasks
) -> Message:
    """Always the same answer, so it can't be used to check which emails have accounts."""
    require_mail()
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or user.email_verified:
        return Message(message=RESENT_MESSAGE)
    latest = db.scalar(
        select(EmailVerification.created_at)
        .where(EmailVerification.user_id == user.id)
        .order_by(EmailVerification.created_at.desc())
        .limit(1)
    )
    if latest is not None and datetime.now(UTC) - aware(latest) < RESEND_AFTER:
        return Message(message=RESENT_MESSAGE)
    send_confirmation(db, user, user.email, request, background)
    db.commit()
    return Message(message=RESENT_MESSAGE)


@router.post(
    "/delete-account",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(per_user("account", 10, 900))],
)
def delete_account(payload: DeleteAccount, user: CurrentUser, db: DbSession) -> Response:
    """Delete the account and everything in it. Needs the password (and a 2FA code if on)."""
    from app.routers.auth import _use_second_factor  # shared check, avoids a circular import

    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect password")
    if user.totp_enabled and not (payload.code and _use_second_factor(user, payload.code)):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect two-factor code")

    db.execute(delete(EmailVerification).where(EmailVerification.user_id == user.id))
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    db.execute(delete(PhotoScanJob).where(PhotoScanJob.user_id == user.id))
    db.delete(user)  # also removes the shelf and profile picture
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
