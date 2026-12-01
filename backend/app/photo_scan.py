"""Read the titles on a photo of disc cases (a shelf of spines, or a cover); match them to TMDB.

Claude reads the photo and returns a list of titles, with the format when the case shows it.
Each title is then searched on TMDB and the most likely result picked, with a few others kept
for "Not this one?". The photo itself is never stored.
"""

import base64
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Literal

import anthropic

from app import tmdb
from app.config import settings

# Media types Claude accepts for images.
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_TITLES = 40

Kind = Literal["movie", "tv", "unknown"]
Format = Literal["dvd", "bluray", "uhd", "unknown"]


class PhotoScanError(Exception):
    """The photo could not be read. The message is safe to show to the user."""


class PhotoScanNotConfiguredError(PhotoScanError):
    """No ANTHROPIC_API_KEY has been set."""


@dataclass
class SpineTitle:
    """One title as read off the photo."""

    title: str
    year: int | None = None
    kind: Kind = "unknown"
    format: Format = "unknown"


@dataclass
class MatchedTitle:
    read: SpineTitle
    best: tmdb.TmdbTitle | None
    others: list[tmdb.TmdbTitle] = field(default_factory=list)


PROMPT = """\
This photo shows DVD, Blu-ray or 4K Ultra HD disc cases: usually a row of spines on a shelf, \
sometimes the front of one or more cases.

List every film or TV show whose title you can read, in order from left to right (top to \
bottom for a stack). For each one give:
- title: the title as printed, without edition words such as "Special Edition", \
"Widescreen", "Director's Cut" or "Region 2". For TV, give the show's name without the season \
("Friends", not "Friends: The Complete Third Season").
- year: the release year only if it is printed on the case, otherwise null.
- kind: "tv" if the case mentions a season, series or episodes; "movie" if it is clearly a \
film; otherwise "unknown".
- format: "uhd" if it says 4K or Ultra HD; "bluray" if it shows the Blu-ray logo or the blue \
Blu-ray band; "dvd" if it shows the DVD logo; otherwise "unknown".

Only include a case whose title you can actually read; never guess a title from artwork or \
colours. List a box set once. If you cannot read any titles, return an empty list."""

SCHEMA = {
    "type": "object",
    "properties": {
        "titles": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "year": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
                    "kind": {"type": "string", "enum": ["movie", "tv", "unknown"]},
                    "format": {"type": "string", "enum": ["dvd", "bluray", "uhd", "unknown"]},
                },
                "required": ["title", "year", "kind", "format"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["titles"],
    "additionalProperties": False,
}


def is_configured() -> bool:
    return bool(settings.anthropic_api_key)


def read_titles(image: bytes, media_type: str) -> list[SpineTitle]:
    """Ask Claude which titles it can read in the photo."""
    if not is_configured():
        raise PhotoScanNotConfiguredError("Photo scanning isn't set up on this server.")
    if media_type not in IMAGE_TYPES:
        raise PhotoScanError("That file isn't a JPEG, PNG, WebP or GIF picture.")

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=90, max_retries=1)
    try:
        response = client.messages.create(
            model=settings.photo_scan_model,
            max_tokens=8000,
            # Reading spines is perception, not deep reasoning: low effort keeps it quick and cheap.
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": base64.standard_b64encode(image).decode("ascii"),
                            },
                        },
                        {"type": "text", "text": PROMPT},
                    ],
                }
            ],
        )
    except anthropic.APIStatusError as exc:
        raise PhotoScanError("Couldn't read the photo just now. Try again in a moment.") from exc
    except anthropic.APIConnectionError as exc:
        raise PhotoScanError("Couldn't reach the photo reader. Try again in a moment.") from exc

    if response.stop_reason == "refusal":
        raise PhotoScanError("Couldn't read this photo. Try another one.")
    text = next((block.text for block in response.content if block.type == "text"), "")
    try:
        rows = json.loads(text)["titles"]
    except (ValueError, KeyError, TypeError) as exc:
        raise PhotoScanError("Couldn't read the photo just now. Try again in a moment.") from exc

    titles = []
    for row in rows[:MAX_TITLES]:
        name = str(row.get("title") or "").strip()
        if not name:
            continue
        year, kind, disc = row.get("year"), row.get("kind"), row.get("format")
        titles.append(
            SpineTitle(
                title=name[:200],
                year=year if isinstance(year, int) and 1880 <= year <= 2100 else None,
                kind=kind if kind in ("movie", "tv") else "unknown",
                format=disc if disc in ("dvd", "bluray", "uhd") else "unknown",
            )
        )
    return titles


def _simplify(title: str) -> str:
    """Lower case, letters and digits only, no leading "the": for comparing titles."""
    words = re.sub(r"[^a-z0-9]+", " ", title.lower()).split()
    if words and words[0] == "the":
        words = words[1:]
    return " ".join(words)


def pick_best(read: SpineTitle, results: list[tmdb.TmdbTitle]) -> tmdb.TmdbTitle | None:
    """The TMDB result the spine most likely is.

    An exact title beats a partial one, the right kind (film or TV) helps, and so does a year
    close to one printed on the case. Ties keep TMDB's own relevance order.
    """
    if not results:
        return None
    wanted = _simplify(read.title)

    def score(pair: tuple[int, tmdb.TmdbTitle]) -> tuple[int, int]:
        rank, result = pair
        points = 0
        if _simplify(result.title) == wanted:
            points += 4
        if read.kind != "unknown" and result.media_type == read.kind:
            points += 2
        if read.year and result.year and abs(read.year - result.year) <= 1:
            points += 2
        return points, -rank

    return max(enumerate(results), key=score)[1]


def _match_one(read: SpineTitle) -> MatchedTitle:
    try:
        results = tmdb.search_titles(read.title, limit=6)
    except tmdb.TmdbError:
        return MatchedTitle(read=read, best=None)
    best = pick_best(read, results)
    return MatchedTitle(read=read, best=best, others=[r for r in results if r is not best][:5])


def match_titles(titles: list[SpineTitle]) -> list[MatchedTitle]:
    """Search TMDB for every title at once (a shelf photo can hold 20 or more)."""
    if not titles:
        return []
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(_match_one, titles))
