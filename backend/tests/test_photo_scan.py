"""Photo scanning: reading titles off a photo of spines. Claude is never called for real."""

import json
from types import SimpleNamespace

import pytest

from app import photo_scan, tmdb
from app.config import settings
from app.photo_scan import SpineTitle

PHOTO = ("shelf.jpg", b"\xff\xd8\xff fake jpeg bytes", "image/jpeg")


@pytest.fixture
def reader(monkeypatch: pytest.MonkeyPatch) -> list[SpineTitle]:
    """Switch photo scanning on with a fake reader. Put the titles it "sees" in the list."""
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    seen: list[SpineTitle] = []
    monkeypatch.setattr(photo_scan, "read_titles", lambda image, media_type: list(seen))
    return seen


def start(client, headers):
    """Send a photo: 202 and a job id straight away (or an error)."""
    return client.post("/api/movies/photo-scan", headers=headers, files={"photo": PHOTO})


def job(client, headers, job_id):
    response = client.get(f"/api/movies/photo-scan/jobs/{job_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def scan(client, headers):
    """Send a photo and return the finished job (jobs run straight away in tests)."""
    response = start(client, headers)
    assert response.status_code == 202, response.text
    return job(client, headers, response.json()["id"])


def test_switched_off_without_a_key(client, auth_headers):
    status = client.get("/api/movies/photo-scan", headers=auth_headers).json()
    assert status == {"enabled": False, "daily_limit": 20, "scans_left": 20}
    assert start(client, auth_headers).status_code == 503


def test_needs_login(client):
    assert client.get("/api/movies/photo-scan").status_code == 401
    assert client.get("/api/movies/photo-scan/jobs/abc").status_code == 401


def test_reads_and_matches_titles(client, auth_headers, reader):
    # Already own one copy of The Matrix.
    client.post(
        "/api/inventory",
        headers=auth_headers,
        json={"title": "The Matrix", "tmdb_id": 603, "media_type": "movie"},
    )
    reader.extend(
        [
            SpineTitle("The Matrix", kind="movie", format="bluray"),
            SpineTitle("Heat", year=1995),
            SpineTitle("A Film Nobody Made"),
        ]
    )

    finished = scan(client, auth_headers)
    assert finished["status"] == "done" and finished["error"] is None
    assert finished["scans_left"] == 19
    body = finished["result"]
    assert body["scans_left"] == 19

    matrix, heat, unknown = body["titles"]
    # "The Matrix" also finds the TV series "The Matrix Chronicles"; the film wins.
    assert matrix["read_title"] == "The Matrix"
    assert matrix["match"]["tmdb_id"] == 603
    assert matrix["match"]["media_type"] == "movie"
    assert matrix["format_guess"] == "bluray"
    assert matrix["owned_count"] == 1
    assert [c["title"] for c in matrix["candidates"]] == ["The Matrix Chronicles"]

    assert heat["match"]["title"] == "Heat"
    assert heat["format_guess"] is None
    assert heat["owned_count"] == 0

    assert unknown["match"] is None
    assert unknown["candidates"] == []


def test_answers_at_once_and_the_job_can_be_followed(client, auth_headers, reader, job_runner):
    """POST doesn't wait for the photo to be read: 202, queued, then done once a worker runs."""
    reader.append(SpineTitle("Heat"))
    job_runner.paused = True

    response = start(client, auth_headers)
    assert response.status_code == 202
    queued = response.json()
    assert queued["status"] == "queued" and queued["result"] is None
    # A queued photo already counts, so a burst can't get past the daily allowance.
    assert queued["scans_left"] == 19
    assert job(client, auth_headers, queued["id"])["status"] == "queued"

    job_runner.run_waiting()
    done = job(client, auth_headers, queued["id"])
    assert done["status"] == "done"
    assert [t["read_title"] for t in done["result"]["titles"]] == ["Heat"]


def test_job_ids_are_random_and_private(client, auth_headers, reader, job_runner):
    from tests.conftest import register_and_login

    job_runner.paused = True
    first = start(client, auth_headers).json()["id"]
    second = start(client, auth_headers).json()["id"]
    assert len(first) == 32 and first != second

    other = register_and_login(client, "someone@example.com")
    response = client.get(f"/api/movies/photo-scan/jobs/{first}", headers=other)
    assert response.status_code == 404
    assert client.get("/api/movies/photo-scan/jobs/nope", headers=auth_headers).status_code == 404


def test_a_job_lost_to_a_restart_is_reported_failed(client, auth_headers, reader, job_runner):
    from datetime import UTC, datetime, timedelta

    from app.database import get_db
    from app.main import app
    from app.models import PhotoScanJob

    job_runner.paused = True  # never runs: as if the app restarted mid-job
    job_id = start(client, auth_headers).json()["id"]
    db = next(app.dependency_overrides[get_db]())
    db.get(PhotoScanJob, job_id).created_at = datetime.now(UTC) - timedelta(minutes=10)
    db.commit()
    db.close()

    lost = job(client, auth_headers, job_id)
    assert lost["status"] == "failed" and "took too long" in lost["error"]
    # A failed job gives the scan back.
    assert lost["scans_left"] == 20


def test_daily_allowance(client, auth_headers, reader, monkeypatch):
    monkeypatch.setattr(settings, "photo_scans_per_day", 2)
    assert scan(client, auth_headers)["scans_left"] == 1
    assert scan(client, auth_headers)["scans_left"] == 0

    response = start(client, auth_headers)
    assert response.status_code == 429
    assert "2 photo scans" in response.json()["detail"]
    status = client.get("/api/movies/photo-scan", headers=auth_headers).json()
    assert status["scans_left"] == 0


def test_allowance_is_per_user(client, auth_headers, reader, monkeypatch):
    from tests.conftest import register_and_login

    monkeypatch.setattr(settings, "photo_scans_per_day", 1)
    assert start(client, auth_headers).status_code == 202
    assert start(client, auth_headers).status_code == 429

    other = register_and_login(client, "someone@example.com")
    assert start(client, other).status_code == 202


def test_a_failed_read_does_not_use_a_scan(client, auth_headers, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")

    def broken(image, media_type):
        raise photo_scan.PhotoScanError("Couldn't read the photo just now.")

    monkeypatch.setattr(photo_scan, "read_titles", broken)
    failed = scan(client, auth_headers)
    assert failed["status"] == "failed"
    assert failed["error"] == "Couldn't read the photo just now."
    assert failed["result"] is None
    status = client.get("/api/movies/photo-scan", headers=auth_headers).json()
    assert status["scans_left"] == 20


def test_an_unexpected_error_fails_the_job_politely(client, auth_headers, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")

    def crash(image, media_type):
        raise RuntimeError("bug")

    monkeypatch.setattr(photo_scan, "read_titles", crash)
    failed = scan(client, auth_headers)
    assert failed["status"] == "failed"
    assert "bug" not in failed["error"]  # no internals shown to the user


def test_rejects_files_that_are_not_pictures(client, auth_headers, reader):
    response = client.post(
        "/api/movies/photo-scan",
        headers=auth_headers,
        files={"photo": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 415


def test_deleting_the_account_removes_its_scans(client, auth_headers, reader):
    assert start(client, auth_headers).status_code == 202
    response = client.post(
        "/api/auth/delete-account", headers=auth_headers, json={"password": "s3cret-pass"}
    )
    assert response.status_code == 204


# --- Picking the right TMDB result -----------------------------------------------------------


def title(name, year, media_type="movie"):
    return tmdb.TmdbTitle(tmdb_id=hash(name) % 1000, title=name, year=year, poster_url=None,
                          media_type=media_type)


def test_exact_title_beats_a_partial_one():
    results = [title("Heat Wave", 2009), title("Heat", 1995)]
    assert photo_scan.pick_best(SpineTitle("Heat"), results).title == "Heat"


def test_leading_the_and_punctuation_are_ignored():
    results = [title("Matrix Reloaded", 2003), title("The Matrix", 1999)]
    assert photo_scan.pick_best(SpineTitle("MATRIX"), results).title == "The Matrix"


def test_kind_and_year_break_ties():
    film, show = title("Fargo", 1996), title("Fargo", 2014, "tv")
    assert photo_scan.pick_best(SpineTitle("Fargo", kind="tv"), [film, show]) is show
    assert photo_scan.pick_best(SpineTitle("Fargo", year=1996), [show, film]) is film
    # Nothing to go on: TMDB's order stands.
    assert photo_scan.pick_best(SpineTitle("Fargo"), [show, film]) is show


def test_no_results_no_match():
    assert photo_scan.pick_best(SpineTitle("Heat"), []) is None


# --- Reading Claude's answer -----------------------------------------------------------------


class FakeClaude:
    """Stands in for anthropic.Anthropic and returns a fixed answer."""

    def __init__(self, answer: dict | None, stop_reason: str = "end_turn"):
        self.answer, self.stop_reason, self.request = answer, stop_reason, None

    def __call__(self, **_kwargs):
        return self

    @property
    def messages(self):
        return self

    def create(self, **request):
        self.request = request
        text = json.dumps(self.answer) if self.answer is not None else ""
        return SimpleNamespace(
            stop_reason=self.stop_reason, content=[SimpleNamespace(type="text", text=text)]
        )


def test_read_titles_cleans_the_answer(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    fake = FakeClaude(
        {
            "titles": [
                {"title": " Heat ", "year": 1995, "kind": "movie", "format": "dvd"},
                {"title": "Friends", "year": 3, "kind": "tv", "format": "unknown"},
                {"title": "", "year": None, "kind": "unknown", "format": "dvd"},
            ]
        }
    )
    monkeypatch.setattr(photo_scan.anthropic, "Anthropic", fake)

    titles = photo_scan.read_titles(b"jpeg", "image/jpeg")
    assert titles == [
        SpineTitle("Heat", 1995, "movie", "dvd"),
        SpineTitle("Friends", None, "tv", "unknown"),
    ]
    assert fake.request["model"] == settings.photo_scan_model
    image = fake.request["messages"][0]["content"][0]
    assert image["type"] == "image" and image["source"]["media_type"] == "image/jpeg"


def test_read_titles_handles_a_refusal(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    monkeypatch.setattr(photo_scan.anthropic, "Anthropic", FakeClaude(None, "refusal"))
    with pytest.raises(photo_scan.PhotoScanError):
        photo_scan.read_titles(b"jpeg", "image/jpeg")


def test_read_titles_needs_a_key():
    with pytest.raises(photo_scan.PhotoScanNotConfiguredError):
        photo_scan.read_titles(b"jpeg", "image/jpeg")
