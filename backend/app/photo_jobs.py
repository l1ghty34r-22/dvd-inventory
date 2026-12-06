"""Photo scans as background jobs.

Reading a photo takes 10 seconds or more. Instead of holding a web request (and one of the
server's worker threads) open for all that time, POST /api/movies/photo-scan saves a job and
answers at once with 202 and the job's id; a worker reads the photo; the browser asks
GET /api/movies/photo-scan/jobs/{id} every couple of seconds until it's done.

Workers are a small thread pool inside the app (`photo_scan_workers`, default 2), separate from
the threads that serve web requests, so a burst of photos queues up instead of slowing every
page. Moving to a separate worker service (arq or RQ on Redis) means another `Runner` with the
same `submit`; the routes and the job table stay as they are.

The photo is only held in memory until it has been read. If the app restarts mid-job, the job
is marked failed the next time someone asks about it (after STALE_AFTER), and a failed job
doesn't count towards the daily allowance.
"""

import logging
import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import catalog, database, photo_scan
from app.config import settings
from app.links import aware
from app.models import PhotoScanJob, User
from app.schemas import PhotoScanTitle

log = logging.getLogger(__name__)

# The daily allowance counts photos sent in the last 24 hours.
ALLOWANCE_WINDOW = timedelta(hours=24)
# A job still not finished after this long was lost (the app restarted): report it failed.
STALE_AFTER = timedelta(minutes=5)
UNFINISHED = ("queued", "running")


class Runner(Protocol):
    def submit(self, work: Callable[..., None], *args: Any) -> None: ...


class ThreadRunner:
    """Runs jobs on a few threads of their own, separate from the web server's."""

    def __init__(self, workers: int) -> None:
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="photo-scan")

    def submit(self, work: Callable[..., None], *args: Any) -> None:
        self._pool.submit(work, *args)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


runner: Runner = ThreadRunner(settings.photo_scan_workers)


def daily_limit(user: User) -> int:
    """Photos a day: demo accounts get a few, since every photo is paid for."""
    return settings.demo_photo_scans if user.is_demo else settings.photo_scans_per_day


def scans_left(db: Session, user: User) -> int:
    since = datetime.now(UTC) - ALLOWANCE_WINDOW
    used = db.scalar(
        select(func.count(PhotoScanJob.id)).where(
            PhotoScanJob.user_id == user.id,
            PhotoScanJob.created_at >= since,
            PhotoScanJob.status != "failed",
        )
    )
    return max(daily_limit(user) - (used or 0), 0)


def start(db: Session, user_id: int, image: bytes, media_type: str) -> PhotoScanJob:
    """Save a queued job (so it counts against the allowance straight away) and hand it over."""
    job = PhotoScanJob(id=secrets.token_hex(16), user_id=user_id, status="queued")
    db.add(job)
    db.commit()
    runner.submit(run, job.id, user_id, image, media_type)
    return job


def run(job_id: str, user_id: int, image: bytes, media_type: str) -> None:
    """The work itself, on a worker thread: read the photo, match the titles, save the result."""
    with database.new_session() as db:
        job = db.get(PhotoScanJob, job_id)
        if job is None:
            return
        job.status = "running"
        db.commit()
        try:
            titles = photo_scan.read_titles(image, media_type)
            job.result = {"titles": _result_titles(db, user_id, photo_scan.match_titles(titles))}
            job.status = "done"
        except photo_scan.PhotoScanError as exc:
            job.status, job.error = "failed", str(exc)[:300]
        except Exception:
            log.exception("Photo scan job %s failed", job_id)
            job.status, job.error = "failed", "Something went wrong reading the photo. Try again."
        job.finished_at = datetime.now(UTC)
        db.commit()


def _result_titles(
    db: Session, user_id: int, matches: list[photo_scan.MatchedTitle]
) -> list[dict[str, Any]]:
    owned = catalog.owned_counts(db, user_id, [m.best for m in matches if m.best is not None])
    return [
        PhotoScanTitle(
            read_title=m.read.title,
            format_guess=None if m.read.format == "unknown" else m.read.format,
            match=catalog.to_result(m.best) if m.best else None,
            candidates=[catalog.to_result(other) for other in m.others],
            owned_count=owned.get((m.best.media_type, m.best.tmdb_id), 0) if m.best else 0,
        ).model_dump()
        for m in matches
    ]


def get_own(db: Session, user_id: int, job_id: str) -> PhotoScanJob | None:
    """A user's job, or None. A job lost to a restart is marked failed here."""
    job = db.get(PhotoScanJob, job_id)
    if job is None or job.user_id != user_id:
        return None
    if job.status in UNFINISHED and aware(job.created_at) < datetime.now(UTC) - STALE_AFTER:
        job.status = "failed"
        job.error = "Reading that photo took too long. Please try again."
        job.finished_at = datetime.now(UTC)
        db.commit()
    return job
