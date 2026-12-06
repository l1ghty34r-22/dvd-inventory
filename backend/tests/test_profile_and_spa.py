from fastapi.testclient import TestClient
from starlette.routing import Mount

from app.main import SinglePageApp, app


def test_profile_for_empty_collection(client, auth_headers):
    body = client.get("/api/inventory/profile", headers=auth_headers).json()
    assert body["email"] == "uros@example.com"
    assert body["total_discs"] == body["added_this_month"] == 0
    assert body["films"] == body["tv_shows"] == body["film_minutes"] == 0


def test_profile_counts_the_collection(client, auth_headers):
    for item in [
        {"title": "The Matrix", "tmdb_id": 603},
        {"title": "The Matrix", "tmdb_id": 603, "format": "uhd"},  # a second copy, in 4K
        {"title": "Heat", "tmdb_id": 949, "format": "bluray"},
        {"title": "x", "tmdb_id": 949, "media_type": "tv"},
        {"title": "Home video"},
    ]:
        assert client.post("/api/inventory", json=item, headers=auth_headers).status_code == 201

    body = client.get("/api/inventory/profile", headers=auth_headers).json()
    assert body["total_discs"] == 5
    assert body["added_this_month"] == 5
    # Titles, not discs: The Matrix twice is one film.
    assert body["films"] == 3
    assert body["tv_shows"] == 1
    # Each film counted once, however many copies: 136 + 170. TV runtimes are left out.
    assert body["film_minutes"] == 306
    # Only the numbers the Profile tab shows; the old breakdowns are gone.
    assert set(body) == {
        "email",
        "member_since",
        "total_discs",
        "films",
        "tv_shows",
        "film_minutes",
        "added_this_month",
    }


def test_profile_counts_only_your_own_discs(client, auth_headers):
    from tests.conftest import register_and_login

    client.post("/api/inventory", json={"title": "Heat", "tmdb_id": 949}, headers=auth_headers)
    other = register_and_login(client, "someone@example.com")
    body = client.get("/api/inventory/profile", headers=other).json()
    assert body["total_discs"] == body["films"] == 0


def test_profile_requires_login(client):
    assert client.get("/api/inventory/profile").status_code == 401


def test_frontend_routes_fall_back_to_index(tmp_path):
    (tmp_path / "index.html").write_text("<p>app</p>")
    (tmp_path / "app.js").write_text("js")
    app.router.routes.append(Mount("/", SinglePageApp(directory=tmp_path, html=True)))
    try:
        web = TestClient(app)
        assert web.get("/").text == "<p>app</p>"
        assert web.get("/dashboard/profile").text == "<p>app</p>"
        assert web.get("/app.js").text == "js"
        assert web.get("/missing.js").status_code == 404
        assert web.get("/api/nope").status_code == 404
    finally:
        app.router.routes.pop()


def test_item_details_from_tmdb(client, auth_headers):
    item = client.post(
        "/api/inventory",
        json={"title": "The Matrix", "tmdb_id": 603, "location": "Shelf A"},
        headers=auth_headers,
    ).json()
    body = client.get(f"/api/inventory/{item['id']}", headers=auth_headers).json()
    assert body["item"]["location"] == "Shelf A"
    assert body["item"]["movie"]["title"] == "The Matrix"
    assert body["details"]["overview"] == "About The Matrix."
    assert body["details"]["cast"] == [
        {"name": "Keanu Reeves", "character": "Neo", "photo_url": None}
    ]
    assert body["details"]["crew_label"] == "Directed by"
    assert body["details_error"] is None


def test_item_details_for_hand_typed_title(client, auth_headers):
    item = client.post("/api/inventory", json={"title": "Home video"}, headers=auth_headers).json()
    body = client.get(f"/api/inventory/{item['id']}", headers=auth_headers).json()
    assert body["details"] is None
    assert body["details_error"] is None


def test_item_details_when_tmdb_fails(client, auth_headers, monkeypatch):
    from app import tmdb

    item = client.post(
        "/api/inventory", json={"title": "Heat", "tmdb_id": 949}, headers=auth_headers
    ).json()

    def broken(tmdb_id, media_type="movie"):
        raise tmdb.TmdbError("down")

    monkeypatch.setattr(tmdb, "get_details", broken)
    body = client.get(f"/api/inventory/{item['id']}", headers=auth_headers).json()
    assert body["item"]["movie"]["title"] == "Heat"
    assert body["details"] is None
    assert "TMDB" in body["details_error"]


def test_item_details_are_private(client, auth_headers):
    from tests.conftest import register_and_login

    item = client.post("/api/inventory", json={"title": "Se7en"}, headers=auth_headers).json()
    other = register_and_login(client, "other@example.com")
    assert client.get(f"/api/inventory/{item['id']}", headers=other).status_code == 404


def test_format_defaults_to_dvd_and_can_be_changed(client, auth_headers):
    item = client.post("/api/inventory", json={"title": "Heat"}, headers=auth_headers).json()
    assert item["format"] == "dvd"
    response = client.patch(
        f"/api/inventory/{item['id']}", json={"format": "bluray"}, headers=auth_headers
    )
    assert response.json()["format"] == "bluray"
    bad = client.post(
        "/api/inventory", json={"title": "Heat", "format": "vhs"}, headers=auth_headers
    )
    assert bad.status_code == 422


def test_patching_format_to_null_keeps_it(client, auth_headers):
    item = client.post(
        "/api/inventory", json={"title": "Heat", "format": "uhd"}, headers=auth_headers
    ).json()
    response = client.patch(
        f"/api/inventory/{item['id']}", json={"format": None}, headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["format"] == "uhd"
