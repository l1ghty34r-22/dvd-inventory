"""The Explore page's lists: trending titles and search, each marked with copies you own."""

from app import tmdb


def own_the_matrix(client, headers, copies=1):
    for _ in range(copies):
        response = client.post(
            "/api/inventory",
            headers=headers,
            json={"title": "The Matrix", "tmdb_id": 603, "media_type": "movie"},
        )
        assert response.status_code == 201, response.text


def test_trending_needs_login(client):
    assert client.get("/api/movies/trending").status_code == 401


def test_trending_lists_films_and_shows(client, auth_headers):
    response = client.get("/api/movies/trending", headers=auth_headers)
    assert response.status_code == 200
    kinds = {(r["media_type"], r["tmdb_id"]) for r in response.json()}
    assert ("movie", 603) in kinds and ("tv", 949) in kinds


def test_results_say_how_many_copies_you_own(client, auth_headers):
    own_the_matrix(client, auth_headers, copies=2)

    found = client.get("/api/movies/search?q=matrix", headers=auth_headers).json()
    owned = {(r["media_type"], r["tmdb_id"]): r["owned_count"] for r in found}
    # The film is owned twice; the TV show with the same TMDB number isn't owned at all.
    assert owned == {("movie", 603): 2, ("tv", 949): 0}

    trending = client.get("/api/movies/trending", headers=auth_headers).json()
    assert next(r for r in trending if r["tmdb_id"] == 603)["owned_count"] == 2


def test_owned_counts_are_per_user(client, auth_headers):
    from tests.conftest import register_and_login

    own_the_matrix(client, auth_headers)
    other = register_and_login(client, "someone@example.com")
    found = client.get("/api/movies/search?q=matrix", headers=other).json()
    assert all(r["owned_count"] == 0 for r in found)


def test_title_pages_get_the_wide_backdrop_still():
    data = {"backdrop_path": "/wide.jpg", "credits": {}}
    details = tmdb._to_details(data, "movie", "credits")
    assert details.backdrop_url == "https://image.tmdb.org/t/p/w1280/wide.jpg"
    assert tmdb._to_details({"credits": {}}, "movie", "credits").backdrop_url is None
