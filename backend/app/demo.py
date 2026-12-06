""""Try the demo": a ready-made account for visitors who want to look around without signing up.

Every click makes a NEW account with a sample shelf, so visitors never see each other's changes
and nobody can spoil the demo for the next person. Demo accounts:

- have no password (nobody can log in to one again) and a made-up @example.com address;
- can't change email, password or two-factor, or delete themselves (deps.no_demo);
- get `demo_photo_scans` photos a day instead of the usual allowance, since photos cost money;
- last DEMO_LIFETIME. Old ones are deleted whenever a new one is made, so no scheduler is needed.

Making them is rate limited per address and in total (routers/auth.py).
"""

import logging
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import tmdb
from app.links import aware
from app.models import InventoryItem, Movie, User
from app.users import delete_user

log = logging.getLogger(__name__)

DEMO_LIFETIME = timedelta(hours=24)
# Not a real password hash: bcrypt rejects it, so no password ever matches.
NO_PASSWORD = "!demo-account"
BIO = "A sample collection to look around. Add, edit or remove anything: it's all yours for a day."


class Sample(NamedTuple):
    media_type: str
    tmdb_id: int
    format: str
    days_ago: int
    condition: str | None = None
    location: str | None = None
    notes: str | None = None


# Newest first on the shelf. A few are from the last week, so "added this month" isn't zero.
SAMPLES = [
    Sample("movie", 27205, "uhd", 2, "Like new", "Living room"),
    Sample("tv", 1396, "bluray", 4, "Good", "Living room", "Complete series box set"),
    Sample("movie", 603, "bluray", 6, "Like new", "Living room"),
    Sample("movie", 155, "uhd", 20, "Like new", "Living room"),
    Sample("movie", 949, "dvd", 35, "Good", "Bedroom", "Director's definitive edition"),
    Sample("movie", 680, "dvd", 41, "Worn case", "Bedroom"),
    Sample("tv", 1438, "dvd", 50, "Good", "Bedroom", "Seasons 1-5"),
    Sample("movie", 120, "bluray", 64, "Like new", "Living room", "Extended edition"),
    Sample("movie", 105, "dvd", 80, "Good", "Bedroom"),
    Sample("movie", 329, "bluray", 95, "Good", "Living room"),
    Sample("movie", 78, "uhd", 110, "Like new", "Living room", "The Final Cut"),
    Sample("tv", 1398, "dvd", 130, "Worn case", "Bedroom"),
    Sample("movie", 862, "dvd", 150, "Scratched", "Kids' shelf", "Disc skips in chapter 12"),
    Sample("movie", 769, "bluray", 170, "Good", "Bedroom"),
    Sample("movie", 348, "dvd", 200, "Good", "Bedroom"),
    Sample("movie", 238, "bluray", 230, "Like new", "Living room"),
]


def create(db: Session) -> User:
    """Clear out expired demo accounts, then make a new one with the sample shelf."""
    delete_expired(db)
    user = User(
        email=f"demo-{secrets.token_hex(6)}@example.com",
        password_hash=NO_PASSWORD,
        email_verified=True,
        is_demo=True,
        bio=BIO,
    )
    db.add(user)
    db.flush()

    now = datetime.now(UTC)
    movies = _sample_movies(db)
    for sample in SAMPLES:
        movie = movies.get((sample.media_type, sample.tmdb_id))
        if movie is None:
            continue  # TMDB didn't answer for this one: the shelf is just a little shorter
        db.add(
            InventoryItem(
                user_id=user.id,
                movie_id=movie.id,
                format=sample.format,
                condition=sample.condition,
                location=sample.location,
                notes=sample.notes,
                added_at=now - timedelta(days=sample.days_ago),
            )
        )
    db.commit()
    return user


def _sample_movies(db: Session) -> dict[tuple[str, int], Movie]:
    """The sample titles' movie rows: the ones already saved, plus any missing ones from TMDB
    (asked in parallel; after the first demo they're all saved, so TMDB isn't asked again)."""
    found: dict[tuple[str, int], Movie] = {}
    for movie in db.scalars(
        select(Movie).where(Movie.tmdb_id.in_([s.tmdb_id for s in SAMPLES]))
    ):
        found.setdefault((movie.media_type, movie.tmdb_id), movie)

    missing = [(s.media_type, s.tmdb_id) for s in SAMPLES if (s.media_type, s.tmdb_id) not in found]
    if missing:
        with ThreadPoolExecutor(max_workers=8) as pool:
            titles = list(pool.map(_fetch, missing))
        for title in titles:
            if title is None:
                continue
            movie = Movie(
                media_type=title.media_type,
                tmdb_id=title.tmdb_id,
                title=title.title,
                year=title.year,
                poster_url=title.poster_url,
                genres=title.genres,
                runtime=title.runtime,
            )
            db.add(movie)
            found[(title.media_type, title.tmdb_id)] = movie
        db.flush()
    return found


def _fetch(key: tuple[str, int]) -> tmdb.TmdbTitle | None:
    media_type, tmdb_id = key
    try:
        return tmdb.get_title(tmdb_id, media_type)
    except tmdb.TmdbError as error:
        log.warning("Demo shelf: TMDB has no %s %s (%s)", media_type, tmdb_id, error)
        return None


def is_expired(user: User) -> bool:
    return user.is_demo and aware(user.created_at) < datetime.now(UTC) - DEMO_LIFETIME


def delete_expired(db: Session, batch: int = 50) -> int:
    """Delete demo accounts past their lifetime (a batch at a time, to keep each call quick)."""
    cutoff = datetime.now(UTC) - DEMO_LIFETIME
    old = db.scalars(
        select(User).where(User.is_demo.is_(True), User.created_at < cutoff).limit(batch)
    ).all()
    for user in old:
        delete_user(db, user)
    if old:
        db.flush()
    return len(old)
