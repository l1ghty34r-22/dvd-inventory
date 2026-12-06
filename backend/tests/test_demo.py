""""Try the demo": a fresh throwaway account with a sample shelf, per visitor."""

from datetime import UTC, datetime, timedelta

import pytest

from app import demo, tmdb
from app.config import settings
from app.database import get_db
from app.main import app
from app.models import Movie, User


@pytest.fixture
def tmdb_knows_everything(monkeypatch):
    """A TMDB that has every sample title. Returns the list of titles it was asked for."""
    asked: list[tuple[str, int]] = []

    def get_title(tmdb_id: int, media_type: str = "movie") -> tmdb.TmdbTitle:
        asked.append((media_type, tmdb_id))
        return tmdb.TmdbTitle(
            tmdb_id=tmdb_id, title=f"Title {tmdb_id}", year=2000, poster_url=None,
            media_type=media_type, genres=["Drama"], runtime=100 if media_type == "movie" else None,
        )

    monkeypatch.setattr(tmdb, "get_title", get_title)
    return asked


def start_demo(client, ip="8.8.8.8"):
    response = client.post("/api/auth/demo", headers={"X-Forwarded-For": ip})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def db_session():
    return next(app.dependency_overrides[get_db]())


def test_demo_logs_in_with_a_sample_shelf(client, tmdb_knows_everything):
    headers = start_demo(client)
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["is_demo"] is True
    assert me["email"].startswith("demo-") and me["email"].endswith("@example.com")

    shelf = client.get("/api/inventory", headers=headers).json()
    assert shelf["total"] == len(demo.SAMPLES)
    assert shelf["items"][0]["movie"]["tmdb_id"] == demo.SAMPLES[0].tmdb_id  # newest first

    profile = client.get("/api/inventory/profile", headers=headers).json()
    assert profile["total_discs"] == len(demo.SAMPLES)
    assert profile["tv_shows"] == 3
    assert profile["added_this_month"] >= 1


def test_each_visitor_gets_their_own_account(client, tmdb_knows_everything):
    first = start_demo(client)
    asked = len(tmdb_knows_everything)
    second = start_demo(client)
    assert len(tmdb_knows_everything) == asked  # the sample titles are saved, not fetched again

    item = client.get("/api/inventory", headers=first).json()["items"][0]
    assert client.delete(f"/api/inventory/{item['id']}", headers=first).status_code == 204
    assert client.get("/api/inventory", headers=second).json()["total"] == len(demo.SAMPLES)

    db = db_session()
    assert db.query(Movie).count() == len(demo.SAMPLES)  # shared, not copied per account
    db.close()


def test_titles_tmdb_doesnt_know_are_left_out(client):
    # The standard fake TMDB only knows The Matrix and Heat of the samples.
    headers = start_demo(client)
    assert client.get("/api/inventory", headers=headers).json()["total"] == 2


def test_a_demo_can_use_the_shelf_and_profile(client, tmdb_knows_everything):
    headers = start_demo(client)
    added = client.post("/api/inventory", json={"title": "Heat", "tmdb_id": 949}, headers=headers)
    assert added.status_code == 201
    edited = client.patch(
        f"/api/inventory/{added.json()['id']}", json={"format": "uhd"}, headers=headers
    )
    assert edited.status_code == 200
    bio = client.patch("/api/auth/profile", json={"bio": "Hi"}, headers=headers)
    assert bio.status_code == 200


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/auth/email", {"new_email": "me@example.com", "password": "x"}),
        ("/api/auth/password", {"current_password": "x", "new_password": "new-pass-123"}),
        ("/api/auth/2fa/setup", {"password": "x"}),
        ("/api/auth/delete-account", {"password": "x"}),
    ],
)
def test_a_demo_cant_change_the_account(client, tmdb_knows_everything, path, body):
    response = client.post(path, json=body, headers=start_demo(client))
    assert response.status_code == 403
    assert "demo account" in response.json()["detail"]


def test_nobody_can_log_in_to_a_demo_account(client, tmdb_knows_everything):
    email = client.get("/api/auth/me", headers=start_demo(client)).json()["email"]
    for password in ("", "!demo-account", "password"):
        response = client.post("/api/auth/login", data={"username": email, "password": password})
        assert response.status_code in (401, 422)
    # Nor reset its password: no link is made.
    client.post("/api/auth/forgot-password", json={"email": email})
    db = db_session()
    user = db.query(User).filter(User.email == email).one()
    assert user.password_hash == demo.NO_PASSWORD
    db.close()


def test_demos_get_a_small_photo_allowance(client, tmdb_knows_everything, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    status = client.get("/api/movies/photo-scan", headers=start_demo(client)).json()
    assert status["daily_limit"] == settings.demo_photo_scans == 3
    assert status["scans_left"] == 3


def test_expired_demos_stop_working_and_are_cleared_out(
    client, tmdb_knows_everything, auth_headers
):
    old = start_demo(client)
    db = db_session()
    db.query(User).filter(User.is_demo.is_(True)).update(
        {"created_at": datetime.now(UTC) - demo.DEMO_LIFETIME - timedelta(minutes=1)}
    )
    db.commit()
    db.close()
    assert client.get("/api/auth/me", headers=old).status_code == 401

    start_demo(client)  # making a new one clears out the old
    db = db_session()
    assert db.query(User).filter(User.is_demo.is_(True)).count() == 1
    assert db.query(User).filter(User.is_demo.is_(False)).count() == 1  # real users untouched
    db.close()
    assert client.get("/api/auth/me", headers=auth_headers).status_code == 200


def test_demos_are_rate_limited_per_address(client, tmdb_knows_everything, monkeypatch):
    monkeypatch.setattr(settings, "rate_limits_enabled", True)
    for _ in range(5):
        start_demo(client, ip="8.8.8.8")
    assert client.post("/api/auth/demo", headers={"X-Forwarded-For": "8.8.8.8"}).status_code == 429
    start_demo(client, ip="1.1.1.1")


def test_the_demo_can_be_switched_off(client, monkeypatch):
    monkeypatch.setattr(settings, "demo_enabled", False)
    assert client.post("/api/auth/demo").status_code == 404
