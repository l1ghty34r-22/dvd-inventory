"""Turning TMDB titles into API results, with how many copies a user owns.

Shared by the movies routes (search, trending) and the photo-scan jobs.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import tmdb
from app.models import InventoryItem, Movie
from app.schemas import MovieSearchResult


def to_result(title: tmdb.TmdbTitle) -> MovieSearchResult:
    return MovieSearchResult(
        tmdb_id=title.tmdb_id,
        media_type=title.media_type,
        title=title.title,
        year=title.year,
        poster_url=title.poster_url,
    )


def owned_counts(
    db: Session, user_id: int, titles: list[tmdb.TmdbTitle]
) -> dict[tuple[str, int], int]:
    """How many copies of each of these titles the user already owns, in one query."""
    ids = {title.tmdb_id for title in titles}
    if not ids:
        return {}
    rows = db.execute(
        select(Movie.media_type, Movie.tmdb_id, func.count(InventoryItem.id))
        .join(InventoryItem.movie)
        .where(InventoryItem.user_id == user_id, Movie.tmdb_id.in_(ids))
        .group_by(Movie.media_type, Movie.tmdb_id)
    ).all()
    return {(media_type, tmdb_id): count for media_type, tmdb_id, count in rows}


def with_owned(db: Session, user_id: int, titles: list[tmdb.TmdbTitle]) -> list[MovieSearchResult]:
    """Results for a page, each with how many copies the user already owns."""
    owned = owned_counts(db, user_id, titles)
    return [
        to_result(title).model_copy(
            update={"owned_count": owned.get((title.media_type, title.tmdb_id), 0)}
        )
        for title in titles
    ]
