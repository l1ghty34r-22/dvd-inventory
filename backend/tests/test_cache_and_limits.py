"""The TMDB cache and shared connection, and rate limits per IP address and per user."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy.exc import OperationalError
from starlette.requests import Request

from app import database, ratelimit, tmdb
from app.cache import cache
from app.config import settings

# --- Cache -----------------------------------------------------------------------------------


def test_cache_keeps_values_until_they_expire(client, monkeypatch):
    cache.set("k", {"a": [1, 2]}, timedelta(minutes=5))
    assert cache.get("k") == {"a": [1, 2]}
    cache.set("k", {"a": "newer"}, timedelta(minutes=5))
    assert cache.get("k") == {"a": "newer"}
    cache.set("old", "x", timedelta(seconds=-1))
    assert cache.get("old") is None
    assert cache.get("never-set") is None


def test_a_broken_cache_is_just_a_miss(client, monkeypatch):
    def down():
        raise OperationalError("SELECT", {}, Exception("database is down"))

    monkeypatch.setattr(database, "new_session", down)
    cache.set("k", 1, timedelta(minutes=5))  # no error
    assert cache.get("k") is None


@pytest.fixture
def fake_tmdb_server(monkeypatch):
    """The real TMDB client code, talking to a fake TMDB. Returns the list of paths called."""
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, json={"results": [], "path": request.url.path})

    monkeypatch.setattr(settings, "tmdb_api_key", "test-key")
    fake = httpx.Client(base_url=tmdb.API_BASE, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(tmdb, "_client", fake)
    return calls


def test_tmdb_answers_are_cached(client, fake_tmdb_server):
    first = tmdb._get("/trending/all/week", ttl=tmdb.TRENDING_TTL)
    second = tmdb._get("/trending/all/week", ttl=tmdb.TRENDING_TTL)
    assert first == second
    assert fake_tmdb_server == ["/3/trending/all/week"]  # asked TMDB once

    tmdb._get("/movie/603", ttl=tmdb.DETAILS_TTL)
    tmdb._get("/movie/603", {"append_to_response": "credits"}, ttl=tmdb.DETAILS_TTL)
    assert len(fake_tmdb_server) == 3  # different questions, different cache entries


def test_uncached_calls_always_go_out(client, fake_tmdb_server):
    tmdb._get("/movie/603")
    tmdb._get("/movie/603")
    assert len(fake_tmdb_server) == 2


def test_the_api_key_never_goes_into_the_cache_key():
    key = tmdb._cache_key("/search/multi", {"query": "heat"})
    assert key.startswith("tmdb:") and len(key) == 69
    assert key == tmdb._cache_key("/search/multi", {"query": "heat"})


def test_one_shared_connection_pool(monkeypatch):
    monkeypatch.setattr(tmdb, "_client", None)
    assert tmdb._http() is tmdb._http()
    tmdb.close()
    assert tmdb._client is None


# --- Working out the visitor's IP address ----------------------------------------------------


def request_with(headers: dict[str, str], peer: str = "10.0.0.2") -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": (peer, 1234)})


def test_client_ip_ignores_a_faked_leftmost_forwarded_address():
    # The visitor can put anything first; the proxy appends the real address last.
    assert ratelimit.client_ip(request_with({"X-Forwarded-For": "1.2.3.4, 8.8.4.4"})) == "8.8.4.4"


def test_client_ip_skips_private_proxy_addresses():
    headers = {"X-Forwarded-For": "8.8.8.8, 10.1.2.3"}
    assert ratelimit.client_ip(request_with(headers)) == "8.8.8.8"


def test_client_ip_prefers_cloudflares_header(monkeypatch):
    headers = {"CF-Connecting-IP": "9.9.9.9", "X-Forwarded-For": "8.8.8.8"}
    assert ratelimit.client_ip(request_with(headers)) == "9.9.9.9"
    monkeypatch.setattr(settings, "client_ip_header", "X-Real-IP")
    assert ratelimit.client_ip(request_with({"X-Real-IP": "4.4.4.4", **headers})) == "4.4.4.4"


def test_client_ip_falls_back_to_the_connection():
    assert ratelimit.client_ip(request_with({})) == "10.0.0.2"


# --- Rate limits -----------------------------------------------------------------------------


@pytest.fixture
def limits_on(monkeypatch):
    monkeypatch.setattr(settings, "rate_limits_enabled", True)


def sign_up(client, n, ip):
    return client.post(
        "/api/auth/register",
        json={"email": f"user{n}@example.com", "password": "s3cret-pass"},
        headers={"X-Forwarded-For": ip},
    )


def test_sign_ups_are_limited_per_address(client, limits_on):
    for n in range(10):
        assert sign_up(client, n, "8.8.8.8").status_code == 201
    refused = sign_up(client, 10, "8.8.8.8")
    assert refused.status_code == 429
    assert int(refused.headers["Retry-After"]) > 0
    assert "Too many requests" in refused.json()["detail"]
    # Someone else, on another address, isn't affected.
    assert sign_up(client, 11, "1.1.1.1").status_code == 201


def test_logins_are_limited_per_email_from_any_address(client, limits_on):
    for n in range(10):
        response = client.post(
            "/api/auth/login",
            data={"username": "nobody@example.com", "password": "x"},
            headers={"X-Forwarded-For": f"8.8.{n}.8"},  # a different address every time
        )
        assert response.status_code == 404
    response = client.post(
        "/api/auth/login",
        data={"username": "nobody@example.com", "password": "x"},
        headers={"X-Forwarded-For": "8.8.99.8"},
    )
    assert response.status_code == 429


def test_searches_are_limited_per_user(client, auth_headers, limits_on):
    for _ in range(120):
        assert client.get("/api/movies/search?q=heat", headers=auth_headers).status_code == 200
    assert client.get("/api/movies/search?q=heat", headers=auth_headers).status_code == 429


def test_the_count_starts_again_in_the_next_window(client, auth_headers, limits_on, monkeypatch):
    now = [1_800_000_000.0]
    monkeypatch.setattr(ratelimit.time, "time", lambda: now[0])
    for _ in range(60):
        client.get("/api/movies/trending", headers=auth_headers)
    assert client.get("/api/movies/trending", headers=auth_headers).status_code == 429
    now[0] += 61
    assert client.get("/api/movies/trending", headers=auth_headers).status_code == 200


def test_limits_can_be_switched_off(client, auth_headers):
    # The default in tests: nothing is counted.
    for _ in range(130):
        client.get("/api/movies/search?q=heat", headers=auth_headers)
    assert client.get("/api/movies/search?q=heat", headers=auth_headers).status_code == 200
