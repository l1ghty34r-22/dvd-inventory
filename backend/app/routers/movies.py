from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from sqlalchemy import delete, func, select

from app import photo_scan, tmdb
from app.config import settings
from app.deps import CurrentUser, DbSession
from app.models import InventoryItem, Movie, PhotoScan
from app.schemas import (
    CastMemberOut,
    MovieSearchResult,
    PhotoScanResult,
    PhotoScanStatus,
    PhotoScanTitle,
    TitleDetails,
    TitlePreview,
)

router = APIRouter(prefix="/api/movies", tags=["movies"])

# The app shrinks photos to about 300 KB before sending; this only stops abuse.
MAX_PHOTO_BYTES = 8 * 1024 * 1024
# The daily allowance counts photos sent in the last 24 hours.
ALLOWANCE_WINDOW = timedelta(hours=24)


@router.get("/search", response_model=list[MovieSearchResult])
def search_titles(
    user: CurrentUser, db: DbSession, q: str = Query(min_length=1, max_length=100)
) -> list[MovieSearchResult]:
    """Look up films and TV shows on TMDB so the user can pick the right one to add."""
    return _with_owned(db, user.id, _ask_tmdb(lambda: tmdb.search_titles(q)))


@router.get("/trending", response_model=list[MovieSearchResult])
def trending(user: CurrentUser, db: DbSession) -> list[MovieSearchResult]:
    """Films and TV shows popular this week, shown on Explore before you search."""
    return _with_owned(db, user.id, _ask_tmdb(tmdb.trending_titles))


def _ask_tmdb(call) -> list[tmdb.TmdbTitle]:
    try:
        return call()
    except tmdb.TmdbNotConfiguredError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except tmdb.TmdbError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc


def _with_owned(
    db: DbSession, user_id: int, titles: list[tmdb.TmdbTitle]
) -> list[MovieSearchResult]:
    """Results for the page, each with how many copies the user already owns."""
    owned = _owned_counts(db, user_id, titles)
    return [
        _to_result(title).model_copy(
            update={"owned_count": owned.get((title.media_type, title.tmdb_id), 0)}
        )
        for title in titles
    ]


def _to_result(title: tmdb.TmdbTitle) -> MovieSearchResult:
    return MovieSearchResult(
        tmdb_id=title.tmdb_id,
        media_type=title.media_type,
        title=title.title,
        year=title.year,
        poster_url=title.poster_url,
    )


def _scans_left(db: DbSession, user_id: int) -> int:
    since = datetime.now(UTC) - ALLOWANCE_WINDOW
    used = db.scalar(
        select(func.count(PhotoScan.id)).where(
            PhotoScan.user_id == user_id, PhotoScan.created_at >= since
        )
    )
    return max(settings.photo_scans_per_day - (used or 0), 0)


@router.get("/photo-scan", response_model=PhotoScanStatus)
def photo_scan_status(user: CurrentUser, db: DbSession) -> PhotoScanStatus:
    """Whether photo scanning is available, and how many photos the user has left today."""
    return PhotoScanStatus(
        enabled=photo_scan.is_configured(),
        daily_limit=settings.photo_scans_per_day,
        scans_left=_scans_left(db, user.id),
    )


@router.post("/photo-scan", response_model=PhotoScanResult)
def scan_photo(user: CurrentUser, db: DbSession, photo: UploadFile = File(...)) -> PhotoScanResult:
    """Read the titles on a photo of disc spines (or a cover) and match each one to TMDB.

    Every photo is paid for by the site, so each user has a daily allowance. A photo that
    fails to be read doesn't count against it. A plain (not async) function on purpose: reading
    a photo takes several seconds, and FastAPI runs plain functions in a worker thread.
    """
    if not photo_scan.is_configured():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Photo scanning isn't set up on this server."
        )
    if _scans_left(db, user.id) <= 0:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"You've used your {settings.photo_scans_per_day} photo scans for today. "
            "Try again tomorrow, or search by title.",
        )
    data = photo.file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "That photo is too big.")
    if photo.content_type not in photo_scan.IMAGE_TYPES:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "That file isn't a JPEG, PNG, WebP or GIF picture.",
        )

    # Count it before calling out, so several photos sent at once can't get past the limit.
    scan = PhotoScan(user_id=user.id)
    db.add(scan)
    db.commit()
    try:
        titles = photo_scan.read_titles(data, photo.content_type)
    except photo_scan.PhotoScanError as exc:
        db.execute(delete(PhotoScan).where(PhotoScan.id == scan.id))
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    matches = photo_scan.match_titles(titles)
    owned = _owned_counts(db, user.id, [m.best for m in matches if m.best is not None])
    return PhotoScanResult(
        titles=[
            PhotoScanTitle(
                read_title=m.read.title,
                format_guess=None if m.read.format == "unknown" else m.read.format,
                match=_to_result(m.best) if m.best else None,
                candidates=[_to_result(other) for other in m.others],
                owned_count=owned.get((m.best.media_type, m.best.tmdb_id), 0) if m.best else 0,
            )
            for m in matches
        ],
        scans_left=_scans_left(db, user.id),
    )


def _owned_counts(
    db: DbSession, user_id: int, titles: list[tmdb.TmdbTitle]
) -> dict[tuple[str, int], int]:
    """How many copies of each of these titles the user already owns."""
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


@router.get("/{media_type}/{tmdb_id}", response_model=TitlePreview)
def preview_title(
    media_type: tmdb.MediaType, tmdb_id: int, user: CurrentUser, db: DbSession
) -> TitlePreview:
    """A title's page from TMDB, with how many copies the user already owns."""
    try:
        title, details = tmdb.get_full(tmdb_id, media_type)
    except tmdb.TmdbNotConfiguredError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except tmdb.TmdbError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not load this title") from exc

    owned_count = (
        db.scalar(
            select(func.count(InventoryItem.id))
            .join(InventoryItem.movie)
            .where(
                InventoryItem.user_id == user.id,
                Movie.media_type == media_type,
                Movie.tmdb_id == tmdb_id,
            )
        )
        or 0
    )
    return TitlePreview(
        tmdb_id=title.tmdb_id,
        media_type=title.media_type,
        title=title.title,
        year=title.year,
        poster_url=title.poster_url,
        genres=title.genres,
        runtime=title.runtime,
        details=TitleDetails(
            overview=details.overview,
            tagline=details.tagline,
            release_date=details.release_date,
            cast=[CastMemberOut(**vars(member)) for member in details.cast],
            crew_label=details.crew_label,
            crew=details.crew,
            seasons=details.seasons,
            episodes=details.episodes,
        ),
        owned_count=owned_count,
    )
