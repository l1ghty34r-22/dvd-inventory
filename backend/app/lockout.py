"""Stop password guessing: lock an account for a while after too many wrong attempts in a row.

Stored on the user, so it holds across restarts. A successful login, or a password reset by
email, clears it.
"""

import math
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status

from app.models import User

MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION = timedelta(minutes=15)


def now() -> datetime:
    return datetime.now(UTC)


def _aware(moment: datetime) -> datetime:
    # SQLite gives back naive datetimes; they were stored as UTC.
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _wait_message(until: datetime) -> str:
    # Round up, so 14 minutes 10 seconds says 15, and a fresh lock says exactly 15.
    minutes = max(1, math.ceil((until - now()).total_seconds() / 60))
    unit = "minute" if minutes == 1 else "minutes"
    return (
        f"Too many failed attempts. For your security this account is locked for {minutes} "
        f"{unit}. Or use Forgot password? to reset it now."
    )


def check_not_locked(user: User) -> None:
    """Refuse straight away while locked, even with the right password, so guessing stops."""
    if user.locked_until is not None and _aware(user.locked_until) > now():
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, _wait_message(_aware(user.locked_until))
        )


def record_failure(user: User) -> HTTPException | None:
    """Count a wrong password or code. Returns the error to raise if this attempt locked it.
    The caller commits."""
    user.failed_logins = (user.failed_logins or 0) + 1
    if user.failed_logins >= MAX_FAILED_ATTEMPTS:
        user.failed_logins = 0
        user.locked_until = now() + LOCK_DURATION
        return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _wait_message(user.locked_until))
    return None


def clear(user: User) -> None:
    user.failed_logins = 0
    user.locked_until = None
