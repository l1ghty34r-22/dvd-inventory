"""Small client for The Movie Database (TMDB) API. Covers both films and TV shows.

One shared HTTP client (a connection pool), so calls reuse open connections instead of
setting up a new HTTPS connection each time. Answers are cached (app/cache.py): trending and
searches for an hour, a title's details for a day. That makes repeat requests quicker and keeps
NeverDisc well inside TMDB's rate limits.
"""

import hashlib
import threading
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal
from urllib.parse import urlencode

import httpx

from app.cache import cache
from app.config import settings

API_BASE = "https://api.themoviedb.org/3"
POSTER_BASE = "https://image.tmdb.org/t/p/w342"
PHOTO_BASE = "https://image.tmdb.org/t/p/w185"
# The wide still behind a title's page.
BACKDROP_BASE = "https://image.tmdb.org/t/p/w1280"
CAST_LIMIT = 12

TRENDING_TTL = timedelta(hours=1)
SEARCH_TTL = timedelta(hours=1)
DETAILS_TTL = timedelta(days=1)

MediaType = Literal["movie", "tv"]
MEDIA_TYPES: tuple[MediaType, ...] = ("movie", "tv")


class TmdbError(Exception):
    """TMDB could not be reached or returned an error."""


class TmdbNotConfiguredError(TmdbError):
    """No TMDB_API_KEY has been set."""


@dataclass
class TmdbTitle:
    tmdb_id: int
    title: str
    year: int | None
    poster_url: str | None
    media_type: MediaType = "movie"
    genres: list[str] = field(default_factory=list)
    runtime: int | None = None


_client: httpx.Client | None = None
_client_lock = threading.Lock()


def _http() -> httpx.Client:
    """The shared client, made on first use. httpx clients are safe to share across threads."""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = httpx.Client(
                    base_url=API_BASE,
                    timeout=10,
                    limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
                )
    return _client


def close() -> None:
    """Close the shared client's connections (on shutdown)."""
    global _client
    if _client is not None:
        _client.close()
        _client = None


def _cache_key(path: str, params: dict[str, str]) -> str:
    # Hashed so any query fits the key column; the API key is never part of it.
    raw = f"{path}?{urlencode(sorted(params.items()))}"
    return "tmdb:" + hashlib.sha256(raw.encode()).hexdigest()


def _get(path: str, params: dict[str, str] | None = None, ttl: timedelta | None = None) -> dict:
    """GET from TMDB. With `ttl`, a cached answer is used if there is one, and saved if not."""
    if not settings.tmdb_api_key:
        raise TmdbNotConfiguredError("TMDB_API_KEY is not configured")
    params = params or {}
    key = _cache_key(path, params)
    if ttl is not None:
        cached = cache.get(key)
        if cached is not None:
            return cached
    try:
        response = _http().get(path, params={"api_key": settings.tmdb_api_key, **params})
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise TmdbError("TMDB request failed") from exc
    if ttl is not None:
        cache.set(key, data, ttl)
    return data


def _to_title(data: dict, media_type: MediaType) -> TmdbTitle:
    # Films have "title" and "release_date"; TV shows have "name" and "first_air_date".
    if media_type == "tv":
        name = data.get("name") or data.get("original_name") or ""
        date = data.get("first_air_date") or ""
        run_times = data.get("episode_run_time") or []
        runtime = run_times[0] if run_times else None
    else:
        name = data.get("title") or data.get("original_title") or ""
        date = data.get("release_date") or ""
        runtime = data.get("runtime")
    poster_path = data.get("poster_path")
    return TmdbTitle(
        tmdb_id=data["id"],
        title=name,
        year=int(date[:4]) if date[:4].isdigit() else None,
        poster_url=f"{POSTER_BASE}{poster_path}" if poster_path else None,
        media_type=media_type,
        # Only the details endpoints return genre names and runtime.
        genres=[genre["name"] for genre in data.get("genres") or [] if genre.get("name")],
        runtime=runtime or None,
    )


def search_titles(query: str, limit: int = 12) -> list[TmdbTitle]:
    """Search films and TV shows together, in TMDB's relevance order."""
    # "Matrix" and " matrix" are the same search, so they share one cache entry.
    query = " ".join(query.lower().split())
    data = _get("/search/multi", {"query": query, "include_adult": "false"}, ttl=SEARCH_TTL)
    results = [
        _to_title(result, result["media_type"])
        for result in data.get("results", [])
        # Multi-search also returns people; skip them.
        if result.get("media_type") in MEDIA_TYPES
    ]
    return results[:limit]


def trending_titles(limit: int = 20) -> list[TmdbTitle]:
    """Films and TV shows popular this week, for browsing before you search."""
    data = _get("/trending/all/week", ttl=TRENDING_TTL)
    results = [
        _to_title(result, result["media_type"])
        for result in data.get("results", [])
        if result.get("media_type") in MEDIA_TYPES
    ]
    return results[:limit]


def get_title(tmdb_id: int, media_type: MediaType = "movie") -> TmdbTitle:
    return _to_title(_get(f"/{media_type}/{tmdb_id}", ttl=DETAILS_TTL), media_type)


@dataclass
class CastMember:
    name: str
    character: str | None
    photo_url: str | None


@dataclass
class TmdbDetails:
    """Everything shown on a title's detail panel."""

    overview: str | None
    tagline: str | None
    release_date: str | None
    cast: list[CastMember]
    # "Directed by" names for films, "Created by" names for TV shows.
    crew_label: str
    crew: list[str]
    seasons: int | None = None
    episodes: int | None = None
    backdrop_url: str | None = None


def _cast_member(person: dict) -> CastMember:
    # TV "aggregate_credits" list every role a person played; films have one "character".
    roles = person.get("roles") or []
    character = person.get("character") or (roles[0].get("character") if roles else None)
    photo = person.get("profile_path")
    return CastMember(
        name=person.get("name") or "",
        character=character or None,
        photo_url=f"{PHOTO_BASE}{photo}" if photo else None,
    )


def get_details(tmdb_id: int, media_type: MediaType = "movie") -> TmdbDetails:
    return get_full(tmdb_id, media_type)[1]


def get_full(tmdb_id: int, media_type: MediaType = "movie") -> tuple[TmdbTitle, TmdbDetails]:
    """Basics (title, year, poster, genres, runtime) and details in a single TMDB call."""
    credits_key = "aggregate_credits" if media_type == "tv" else "credits"
    data = _get(f"/{media_type}/{tmdb_id}", {"append_to_response": credits_key}, ttl=DETAILS_TTL)
    return _to_title(data, media_type), _to_details(data, media_type, credits_key)


def _to_details(data: dict, media_type: MediaType, credits_key: str) -> TmdbDetails:
    credits = data.get(credits_key) or {}
    cast = [_cast_member(person) for person in (credits.get("cast") or [])[:CAST_LIMIT]]

    if media_type == "tv":
        crew_label = "Created by"
        crew = [person["name"] for person in data.get("created_by") or [] if person.get("name")]
        release_date = data.get("first_air_date")
    else:
        crew_label = "Directed by"
        crew = [
            person["name"]
            for person in credits.get("crew") or []
            if person.get("job") == "Director" and person.get("name")
        ]
        release_date = data.get("release_date")

    return TmdbDetails(
        overview=data.get("overview") or None,
        tagline=data.get("tagline") or None,
        release_date=release_date or None,
        cast=[member for member in cast if member.name],
        crew_label=crew_label,
        crew=list(dict.fromkeys(crew)),  # Drop duplicates, keep order.
        seasons=data.get("number_of_seasons") if media_type == "tv" else None,
        episodes=data.get("number_of_episodes") if media_type == "tv" else None,
        backdrop_url=(
            f"{BACKDROP_BASE}{data['backdrop_path']}" if data.get("backdrop_path") else None
        ),
    )
