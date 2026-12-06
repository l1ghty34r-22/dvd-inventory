from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import database, photo_jobs, tmdb
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models import User

FAKE_TMDB = {
    ("movie", 603): tmdb.TmdbTitle(
        tmdb_id=603,
        title="The Matrix",
        year=1999,
        poster_url="https://image.tmdb.org/t/p/w342/matrix.jpg",
        genres=["Action", "Science Fiction"],
        runtime=136,
    ),
    ("movie", 949): tmdb.TmdbTitle(
        tmdb_id=949,
        title="Heat",
        year=1995,
        poster_url=None,
        genres=["Action", "Crime"],
        runtime=170,
    ),
    # Same TMDB id as Heat on purpose: film and TV ids overlap.
    ("tv", 949): tmdb.TmdbTitle(
        tmdb_id=949,
        title="The Matrix Chronicles",
        year=2003,
        poster_url=None,
        media_type="tv",
        genres=["Animation"],
        runtime=22,
    ),
}


@pytest.fixture(autouse=True)
def fake_tmdb(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never call the real TMDB API."""

    def get_title(tmdb_id: int, media_type: str = "movie") -> tmdb.TmdbTitle:
        if (media_type, tmdb_id) not in FAKE_TMDB:
            raise tmdb.TmdbError("not found")
        return FAKE_TMDB[(media_type, tmdb_id)]

    def search_titles(query: str, limit: int = 12) -> list[tmdb.TmdbTitle]:
        return [t for t in FAKE_TMDB.values() if query.lower() in t.title.lower()][:limit]

    def get_details(tmdb_id: int, media_type: str = "movie") -> tmdb.TmdbDetails:
        if (media_type, tmdb_id) not in FAKE_TMDB:
            raise tmdb.TmdbError("not found")
        return tmdb.TmdbDetails(
            overview=f"About {FAKE_TMDB[(media_type, tmdb_id)].title}.",
            tagline=None,
            release_date="1999-03-31",
            cast=[tmdb.CastMember(name="Keanu Reeves", character="Neo", photo_url=None)],
            crew_label="Created by" if media_type == "tv" else "Directed by",
            crew=["Lana Wachowski", "Lilly Wachowski"],
            seasons=1 if media_type == "tv" else None,
            episodes=9 if media_type == "tv" else None,
        )

    monkeypatch.setattr(tmdb, "get_title", get_title)

    def get_full(tmdb_id: int, media_type: str = "movie"):
        return get_title(tmdb_id, media_type), get_details(tmdb_id, media_type)

    monkeypatch.setattr(tmdb, "get_details", get_details)
    monkeypatch.setattr(tmdb, "get_full", get_full)
    monkeypatch.setattr(tmdb, "search_titles", search_titles)
    monkeypatch.setattr(tmdb, "trending_titles", lambda limit=20: list(FAKE_TMDB.values())[:limit])


@pytest.fixture(autouse=True)
def no_photo_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never call Claude: photo scanning starts switched off (no key)."""
    monkeypatch.setattr(settings, "anthropic_api_key", "")


class InlineRunner:
    """Runs a photo-scan job straight away, so tests don't wait on a worker thread."""

    def __init__(self) -> None:
        self.paused = False
        self.waiting: list = []

    def submit(self, work, *args) -> None:
        if self.paused:
            self.waiting.append((work, args))  # a test can look at a queued job, then run it
        else:
            work(*args)

    def run_waiting(self) -> None:
        while self.waiting:
            work, args = self.waiting.pop(0)
            work(*args)


@pytest.fixture(autouse=True)
def job_runner(monkeypatch: pytest.MonkeyPatch) -> InlineRunner:
    runner = InlineRunner()
    monkeypatch.setattr(photo_jobs, "runner", runner)
    return runner


@pytest.fixture(autouse=True)
def no_rate_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rate limits off, so tests can sign up freely. test_cache_and_limits turns them on."""
    monkeypatch.setattr(settings, "rate_limits_enabled", False)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """A test client backed by a fresh in-memory SQLite database."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    # Background jobs, the cache and rate limits open their own sessions: same test database.
    monkeypatch.setattr(database, "SessionLocal", TestSession)
    # No "with" block on purpose: that would run the lifespan against the real database.
    yield TestClient(app)
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def register_and_login(client: TestClient, email: str, password: str = "s3cret-pass") -> dict:
    """Create a user and return the Authorization header for them."""
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    # Skip the confirmation email: mark the address confirmed straight in the database.
    db = next(app.dependency_overrides[get_db]())
    db.query(User).filter(User.email == email.lower()).update({"email_verified": True})
    db.commit()
    db.close()
    response = client.post("/api/auth/login", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def auth_headers(client: TestClient) -> dict:
    return register_and_login(client, "uros@example.com")
