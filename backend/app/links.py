"""Helpers for the one-time links NeverDisc emails (password reset, email confirmation)."""

import hashlib
from datetime import UTC, datetime

from fastapi import HTTPException, Request, status

from app.config import settings


def hash_token(token: str) -> str:
    """Only a hash of each link's token is stored, so a leaked database can't be used."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def aware(moment: datetime) -> datetime:
    # SQLite gives back naive datetimes; treat them as UTC like we stored them.
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def site_url(request: Request) -> str:
    """Where links in emails point. In production only the configured APP_URL is used:
    taking it from the request would let someone make the email link to their own site."""
    if settings.app_url:
        return settings.app_url.rstrip("/")
    if settings.app_env == "production":
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Emails aren't set up yet (APP_URL is empty)"
        )
    return (request.headers.get("origin") or str(request.base_url)).rstrip("/")
