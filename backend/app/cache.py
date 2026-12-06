"""A small key-value cache with expiry, kept in the database (table api_cache).

Used for answers from TMDB, so the same search or title isn't fetched again and again. The
interface is what a Redis cache offers (get, and set with a time to live), so swapping in Redis
later means writing one class with these two methods and assigning it to `cache`.

A cache must never break the thing it speeds up: if the database can't be read or written, it
logs a warning and behaves as a miss.
"""

import logging
import random
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError

from app import database
from app.links import aware
from app.models import ApiCache

log = logging.getLogger(__name__)

# On about one write in 20, also delete expired entries, so the table doesn't grow forever.
SWEEP_CHANCE = 0.05


class Cache(Protocol):
    def get(self, key: str) -> Any | None: ...

    def set(self, key: str, value: Any, ttl: timedelta) -> None: ...


class DatabaseCache:
    def get(self, key: str) -> Any | None:
        try:
            with database.new_session() as db:
                row = db.get(ApiCache, key)
                if row is None or aware(row.expires_at) <= datetime.now(UTC):
                    return None
                return row.value
        except SQLAlchemyError:
            log.warning("Cache read failed for %s", key, exc_info=True)
            return None

    def set(self, key: str, value: Any, ttl: timedelta) -> None:
        now = datetime.now(UTC)
        try:
            with database.new_session() as db:
                # merge: insert, or overwrite an expired or older copy.
                db.merge(ApiCache(key=key, value=value, expires_at=now + ttl))
                if random.random() < SWEEP_CHANCE:
                    db.execute(delete(ApiCache).where(ApiCache.expires_at < now))
                db.commit()
        except SQLAlchemyError:
            # Two requests caching the same answer at once: one wins, which is fine.
            log.warning("Cache write failed for %s", key, exc_info=True)


cache: Cache = DatabaseCache()
