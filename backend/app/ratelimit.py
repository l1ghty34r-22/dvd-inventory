"""Rate limits: at most N requests per time window, per IP address or per user.

Counted in the database (table rate_limits) in fixed windows: each request adds one to the
counter for (limit, caller, current window) with a single atomic upsert, so every copy of the
app shares the same counts. Swapping in Redis later means a class with the same `hit` method
(INCR + EXPIRE) assigned to `limiter`.

These sit on top of the account lockout (5 wrong passwords lock an account): the lockout
protects one account, these stop one address or user from hammering the server.
"""

import ipaddress
import logging
import random
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

from fastapi import HTTPException, Request, status
from sqlalchemy import delete
from sqlalchemy.dialects import postgresql, sqlite

from app import database
from app.config import settings
from app.deps import CurrentUser
from app.models import RateLimitCounter

log = logging.getLogger(__name__)

SWEEP_CHANCE = 0.02


class Limiter(Protocol):
    def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        """Count one request. Returns (requests so far in this window, seconds until it ends)."""
        ...


class DatabaseLimiter:
    def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        now = time.time()
        window = int(now // window_seconds)
        ends = (window + 1) * window_seconds
        with database.new_session() as db:
            dialect = postgresql if db.get_bind().dialect.name == "postgresql" else sqlite
            upsert = (
                dialect.insert(RateLimitCounter)
                .values(
                    key=f"{key}:{window}", count=1, expires_at=datetime.fromtimestamp(ends, UTC)
                )
                .on_conflict_do_update(
                    index_elements=[RateLimitCounter.key],
                    set_={"count": RateLimitCounter.count + 1},
                )
                .returning(RateLimitCounter.count)
            )
            count = db.execute(upsert).scalar_one()
            if random.random() < SWEEP_CHANCE:
                db.execute(
                    delete(RateLimitCounter).where(
                        RateLimitCounter.expires_at < datetime.now(UTC)
                    )
                )
            db.commit()
        return count, max(1, int(ends - now))


limiter: Limiter = DatabaseLimiter()


def _public(address: str) -> bool:
    try:
        return ipaddress.ip_address(address).is_global
    except ValueError:
        return False


def client_ip(request: Request) -> str:
    """The visitor's IP address, as best it can be known behind a hosting proxy.

    The leftmost X-Forwarded-For entry is whatever the visitor sent, so it isn't trusted. In
    order: a header named in CLIENT_IP_HEADER; the one Cloudflare sets (Render sits behind
    Cloudflare); the rightmost public address in X-Forwarded-For (added by the proxy); the
    address that connected.
    """
    for header in filter(None, [settings.client_ip_header, "true-client-ip", "cf-connecting-ip"]):
        value = request.headers.get(header, "").split(",")[0].strip()
        if value:
            return value
    forwarded = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",")]
    for address in reversed(forwarded):
        if _public(address):
            return address
    return request.client.host if request.client else "unknown"


def check(name: str, who: str, times: int, per_seconds: int) -> None:
    """Count a request against a limit; raise 429 (with Retry-After) once it's over."""
    if not settings.rate_limits_enabled:
        return
    count, retry_after = limiter.hit(f"{name}:{who}", per_seconds)
    if count > times:
        if count == times + 1:  # log once per window, not on every refused request
            log.warning("Rate limit %s reached by %s", name, who)
        minutes = (retry_after + 59) // 60
        wait = f"{retry_after} seconds" if retry_after < 120 else f"{minutes} minutes"
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many requests. Please wait {wait} and try again.",
            headers={"Retry-After": str(retry_after)},
        )


def per_ip(name: str, times: int, per_seconds: int) -> Callable[[Request], None]:
    """A route dependency: at most `times` requests per `per_seconds` from one IP address."""

    def dependency(request: Request) -> None:
        check(name, client_ip(request), times, per_seconds)

    return dependency


def per_user(name: str, times: int, per_seconds: int) -> Callable[..., None]:
    """A route dependency: at most `times` requests per `per_seconds` from one logged-in user."""

    def dependency(user: CurrentUser) -> None:
        check(name, f"user{user.id}", times, per_seconds)

    return dependency
