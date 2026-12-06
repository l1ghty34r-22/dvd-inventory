import base64
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select, tuple_

from app import tmdb
from app.deps import CurrentUser, DbSession
from app.models import InventoryItem, Movie
from app.schemas import (
    CastMemberOut,
    InventoryItemCreate,
    InventoryItemDetails,
    InventoryItemOut,
    InventoryItemUpdate,
    InventoryPage,
    ProfileStats,
    TitleDetails,
)

router = APIRouter(prefix="/api/inventory", tags=["inventory"])


def _find_or_create_movie(db: DbSession, payload: InventoryItemCreate) -> Movie:
    if payload.tmdb_id is not None:
        query = select(Movie).where(
            Movie.media_type == payload.media_type, Movie.tmdb_id == payload.tmdb_id
        )
    else:
        query = select(Movie).where(
            Movie.media_type == payload.media_type,
            Movie.tmdb_id.is_(None),
            func.lower(Movie.title) == payload.title.lower(),
            Movie.year.is_(None) if payload.year is None else Movie.year == payload.year,
        )
    movie = db.scalar(query)
    if movie is None:
        movie = _new_movie(payload)
        db.add(movie)
        db.flush()
    return movie


def _new_movie(payload: InventoryItemCreate) -> Movie:
    if payload.tmdb_id is not None:
        # Prefer TMDB's own data over whatever the client sent.
        try:
            details = tmdb.get_title(payload.tmdb_id, payload.media_type)
        except tmdb.TmdbError:
            pass  # Fall back to the submitted fields so adding still works offline.
        else:
            return Movie(
                media_type=details.media_type,
                tmdb_id=details.tmdb_id,
                title=details.title or payload.title,
                year=details.year,
                poster_url=details.poster_url,
                genres=details.genres,
                runtime=details.runtime,
            )
    return Movie(
        media_type=payload.media_type,
        tmdb_id=payload.tmdb_id,
        title=payload.title,
        year=payload.year,
        poster_url=payload.poster_url,
        genres=[],
    )


def _get_own_item(db: DbSession, user_id: int, item_id: int) -> InventoryItem:
    item = db.get(InventoryItem, item_id)
    # 404 (not 403) so we do not reveal that another user's item exists.
    if item is None or item.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    return item


def _contains(text: str) -> str:
    """An ILIKE pattern for `text` anywhere, with % and _ matched literally, not as wildcards."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _cursor_for(item: InventoryItem) -> str:
    """Where the next page starts: just after this disc (its added time, then id for ties)."""
    raw = f"{item.added_at.isoformat()}|{item.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _read_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        stamp, item_id = raw.rsplit("|", 1)
        return datetime.fromisoformat(stamp), int(item_id)
    except (ValueError, UnicodeDecodeError) as exc:  # binascii.Error is a ValueError
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid page cursor") from exc


@router.get("", response_model=InventoryPage)
def list_items(
    user: CurrentUser,
    db: DbSession,
    q: str | None = Query(default=None, max_length=100, description="Filter by title"),
    limit: int = Query(default=60, ge=1, le=100),
    after: str | None = Query(default=None, description="next_cursor from the previous page"),
) -> InventoryPage:
    """Your discs, newest first, a page at a time.

    Paged by position ("the discs after this one"), not by count ("skip 500"): the database
    jumps straight to the right place through the (user_id, added_at, id) index, so the last
    page is as quick as the first, and a disc added meanwhile doesn't shift what comes next.
    """
    filters = [InventoryItem.user_id == user.id]
    if q and q.strip():
        # On PostgreSQL the trigram index on movies.title serves this ILIKE '%...%'.
        filters.append(Movie.title.ilike(_contains(q.strip()), escape="\\"))

    total = db.scalar(
        select(func.count(InventoryItem.id)).join(InventoryItem.movie).where(*filters)
    )

    if after:
        added_at, item_id = _read_cursor(after)
        # A row comparison, (added_at, id) < (..., ...): the database reads it as one range on
        # the index and starts right there, rather than scanning down from the newest disc.
        filters.append(tuple_(InventoryItem.added_at, InventoryItem.id) < tuple_(added_at, item_id))
    # One extra row tells us whether there is another page, without a second query.
    rows = db.scalars(
        select(InventoryItem)
        .join(InventoryItem.movie)
        .where(*filters)
        .order_by(InventoryItem.added_at.desc(), InventoryItem.id.desc())
        .limit(limit + 1)
    ).all()
    items = list(rows[:limit])
    more = len(rows) > limit
    return InventoryPage(
        items=items, total=total or 0, next_cursor=_cursor_for(items[-1]) if more else None
    )


@router.get("/profile", response_model=ProfileStats)
def profile(user: CurrentUser, db: DbSession) -> ProfileStats:
    """The numbers on the Profile tab, counted by the database in two queries.

    Not cached on the server: both queries are indexed counts over one user's discs. The
    browser keeps the answer and asks again only after a disc is added or removed, and a
    server-side cache would go stale whenever more than one copy of the app is running.
    """
    mine = InventoryItem.user_id == user.id
    month_start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    discs, added_this_month = db.execute(
        select(
            func.count(InventoryItem.id),
            func.count(InventoryItem.id).filter(InventoryItem.added_at >= month_start),
        ).where(mine)
    ).one()

    # Titles, not discs: two copies of a film count once (and its runtime once).
    is_tv = Movie.media_type == "tv"
    films, tv_shows, film_minutes = db.execute(
        select(
            func.count(Movie.id).filter(~is_tv),
            func.count(Movie.id).filter(is_tv),
            # TMDB gives TV runtimes per episode, so only films count towards hours.
            func.coalesce(func.sum(Movie.runtime).filter(~is_tv), 0),
        ).where(Movie.id.in_(select(InventoryItem.movie_id).where(mine)))
    ).one()

    return ProfileStats(
        email=user.email,
        member_since=user.created_at,
        total_discs=discs,
        films=films,
        tv_shows=tv_shows,
        film_minutes=film_minutes,
        added_this_month=added_this_month,
    )


@router.post("", response_model=InventoryItemOut, status_code=status.HTTP_201_CREATED)
def add_item(payload: InventoryItemCreate, user: CurrentUser, db: DbSession) -> InventoryItem:
    movie = _find_or_create_movie(db, payload)
    item = InventoryItem(
        user_id=user.id,
        movie_id=movie.id,
        format=payload.format,
        condition=payload.condition,
        location=payload.location,
        notes=payload.notes,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/{item_id}", response_model=InventoryItemDetails)
def get_item(item_id: int, user: CurrentUser, db: DbSession) -> InventoryItemDetails:
    """One disc on the shelf, with the title's description, cast and crew from TMDB."""
    item = _get_own_item(db, user.id, item_id)
    movie = item.movie
    result = InventoryItemDetails(item=InventoryItemOut.model_validate(item), details=None)
    if movie.tmdb_id is None:
        return result

    try:
        full = tmdb.get_details(movie.tmdb_id, movie.media_type)
    except tmdb.TmdbNotConfiguredError:
        result.details_error = "Details need a TMDB key on the server."
        return result
    except tmdb.TmdbError:
        result.details_error = "Could not load details from TMDB. Try again in a moment."
        return result

    result.details = TitleDetails(
        overview=full.overview,
        tagline=full.tagline,
        release_date=full.release_date,
        cast=[CastMemberOut(**vars(member)) for member in full.cast],
        crew_label=full.crew_label,
        crew=full.crew,
        seasons=full.seasons,
        episodes=full.episodes,
        backdrop_url=full.backdrop_url,
    )
    return result


@router.patch("/{item_id}", response_model=InventoryItemOut)
def update_item(
    item_id: int, payload: InventoryItemUpdate, user: CurrentUser, db: DbSession
) -> InventoryItem:
    item = _get_own_item(db, user.id, item_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "format" and value is None:
            continue  # A disc always has a format; null means "leave it".
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, user: CurrentUser, db: DbSession) -> None:
    item = _get_own_item(db, user.id, item_id)
    db.delete(item)
    db.commit()
