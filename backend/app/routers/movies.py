from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select

from app import catalog, photo_jobs, photo_scan, tmdb
from app.deps import CurrentUser, DbSession
from app.models import InventoryItem, Movie
from app.ratelimit import per_user
from app.schemas import (
    CastMemberOut,
    MovieSearchResult,
    PhotoScanJobOut,
    PhotoScanResult,
    PhotoScanStatus,
    TitleDetails,
    TitlePreview,
)

router = APIRouter(prefix="/api/movies", tags=["movies"])

# The app shrinks photos to about 300 KB before sending; this only stops abuse.
MAX_PHOTO_BYTES = 8 * 1024 * 1024


@router.get(
    "/search",
    response_model=list[MovieSearchResult],
    # Typing searches as you go, so this is generous; it stops scripts, not people.
    dependencies=[Depends(per_user("search", 120, 60))],
)
def search_titles(
    user: CurrentUser, db: DbSession, q: str = Query(min_length=1, max_length=100)
) -> list[MovieSearchResult]:
    """Look up films and TV shows on TMDB so the user can pick the right one to add."""
    return catalog.with_owned(db, user.id, _ask_tmdb(lambda: tmdb.search_titles(q)))


@router.get(
    "/trending",
    response_model=list[MovieSearchResult],
    dependencies=[Depends(per_user("trending", 60, 60))],
)
def trending(user: CurrentUser, db: DbSession) -> list[MovieSearchResult]:
    """Films and TV shows popular this week, shown on Explore before you search."""
    return catalog.with_owned(db, user.id, _ask_tmdb(tmdb.trending_titles))


def _ask_tmdb(call) -> list[tmdb.TmdbTitle]:
    try:
        return call()
    except tmdb.TmdbNotConfiguredError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except tmdb.TmdbError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc


@router.get("/photo-scan", response_model=PhotoScanStatus)
def photo_scan_status(user: CurrentUser, db: DbSession) -> PhotoScanStatus:
    """Whether photo scanning is available, and how many photos the user has left today."""
    return PhotoScanStatus(
        enabled=photo_scan.is_configured(),
        daily_limit=photo_jobs.daily_limit(user),
        scans_left=photo_jobs.scans_left(db, user),
    )


@router.post(
    "/photo-scan",
    response_model=PhotoScanJobOut,
    status_code=status.HTTP_202_ACCEPTED,
    # On top of the daily allowance: no bursts of photos from one account.
    dependencies=[Depends(per_user("photo-scan", 10, 600))],
)
def scan_photo(user: CurrentUser, db: DbSession, photo: UploadFile = File(...)) -> PhotoScanJobOut:
    """Start reading the titles on a photo of disc spines (or a cover). Answers at once.

    Returns 202 and a job id; GET /photo-scan/jobs/{id} gives the result when it's ready
    (usually 10-20 seconds). Every photo is paid for by the site, so each user has a daily
    allowance; a photo that fails to be read doesn't count against it.
    """
    if not photo_scan.is_configured():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Photo scanning isn't set up on this server."
        )
    if photo_jobs.scans_left(db, user) <= 0:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"You've used your {photo_jobs.daily_limit(user)} photo scans for today. "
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

    job = photo_jobs.start(db, user.id, data, photo.content_type)
    return PhotoScanJobOut(
        id=job.id, status=job.status, scans_left=photo_jobs.scans_left(db, user)
    )


@router.get(
    "/photo-scan/jobs/{job_id}",
    response_model=PhotoScanJobOut,
    # The page asks every couple of seconds while a photo is read.
    dependencies=[Depends(per_user("photo-scan-poll", 240, 60))],
)
def photo_scan_job(job_id: str, user: CurrentUser, db: DbSession) -> PhotoScanJobOut:
    """How a photo scan is getting on, and its result once it's done."""
    job = photo_jobs.get_own(db, user.id, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo scan not found")
    left = photo_jobs.scans_left(db, user)
    return PhotoScanJobOut(
        id=job.id,
        status=job.status,
        error=job.error,
        scans_left=left,
        result=PhotoScanResult(titles=job.result["titles"], scans_left=left)
        if job.status == "done" and job.result
        else None,
    )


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
            backdrop_url=details.backdrop_url,
        ),
        owned_count=owned_count,
    )
