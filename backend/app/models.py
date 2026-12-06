from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Bumped when the password changes, which signs out every other device (tokens carry it).
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Two-factor authentication. The secret is set while setting up, and only counts once
    # totp_enabled is true. totp_last_step stops the same code being used twice.
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    totp_last_step: Mapped[int | None] = mapped_column(Integer)
    # SHA-256 hashes of the unused one-time recovery codes.
    recovery_codes: Mapped[list[str] | None] = mapped_column(JSON)

    # A few lines about yourself, shown on your profile.
    bio: Mapped[str | None] = mapped_column(Text)

    # Set once the owner clicks the link in the confirmation email sent at sign-up.
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")

    # Wrong passwords / two-factor codes in a row, and when a lock from too many of them ends.
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # A throwaway account from "Try the demo" (app/demo.py): no password, deleted after a day.
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")

    items: Mapped[list["InventoryItem"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    avatar: Mapped["Avatar | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def avatar_url(self) -> str | None:
        return f"/api/avatars/{self.avatar.key}" if self.avatar else None


class Avatar(Base):
    """A user's profile picture, kept in the database so it survives redeploys.

    `key` is random and changes with every upload, so the picture's address can't be guessed
    and browsers can cache each version for good.
    """

    __tablename__ = "avatars"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    content_type: Mapped[str] = mapped_column(String(20))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="avatar")


class Movie(Base):
    """Shared film or TV show metadata. Fetched once, referenced by many inventory items."""

    __tablename__ = "movies"
    __table_args__ = (
        # TMDB numbers films and TV shows separately, so an id is only unique within its type.
        Index("uq_movies_media_tmdb", "media_type", "tmdb_id", unique=True),
        # Trigram index, so "title contains ..." searches use an index instead of reading every
        # title. PostgreSQL only (pg_trgm, migration 0003); elsewhere a plain index.
        Index(
            "ix_movies_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    media_type: Mapped[str] = mapped_column(String(10), default="movie", server_default="movie")
    tmdb_id: Mapped[int | None] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    year: Mapped[int | None] = mapped_column(Integer)
    poster_url: Mapped[str | None] = mapped_column(String(500))
    genres: Mapped[list[str]] = mapped_column(JSON, default=list)
    runtime: Mapped[int | None] = mapped_column(Integer)


class InventoryItem(Base):
    """One physical DVD owned by one user."""

    __tablename__ = "inventory_items"
    # The shelf is read newest first, a page at a time, from where the last page ended.
    __table_args__ = (Index("ix_inventory_items_user_added", "user_id", "added_at", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id"), index=True)
    # "dvd", "bluray" or "uhd" (4K Ultra HD Blu-ray).
    format: Mapped[str] = mapped_column(String(10), default="dvd", server_default="dvd")
    condition: Mapped[str | None] = mapped_column(String(50))
    location: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    owner: Mapped[User] = relationship(back_populates="items")
    movie: Mapped[Movie] = relationship(lazy="joined")


class PhotoScanJob(Base):
    """One photo sent to be read, as a background job. The photo itself is never stored.

    Jobs in the last 24 hours that didn't fail count towards the user's daily allowance.
    """

    __tablename__ = "photo_scan_jobs"

    # Random, so job ids can't be guessed or counted.
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # "queued", "running", "done" or "failed".
    status: Mapped[str] = mapped_column(String(10), default="queued")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The titles read and matched (PhotoScanResult without scans_left), once done.
    result: Mapped[Any | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(String(300))


class ApiCache(Base):
    """Answers from outside services (TMDB), kept until they expire. See app/cache.py."""

    __tablename__ = "api_cache"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class RateLimitCounter(Base):
    """Requests counted for one limit, one caller and one time window. See app/ratelimit.py."""

    __tablename__ = "rate_limits"

    # e.g. "login-ip:203.0.113.9:5900321": the limit, who, and which window.
    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class PasswordReset(Base):
    """A "forgot password" link. Only a hash of the token is stored; it works once, for an hour."""

    __tablename__ = "password_resets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmailVerification(Base):
    """A "confirm your email" link: sent at sign-up, and to the new address when it changes.

    `email` is the address being confirmed; for a change it only becomes the account's email
    once the link is clicked. Only a hash of the token is stored; it works once, for 24 hours.
    """

    __tablename__ = "email_verifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
