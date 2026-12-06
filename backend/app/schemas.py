from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

MediaType = Literal["movie", "tv"]
# DVD, Blu-ray, or 4K Ultra HD Blu-ray.
DiscFormat = Literal["dvd", "bluray", "uhd"]


def _password_fits_bcrypt(value: str) -> str:
    # bcrypt only hashes the first 72 bytes, so reject anything longer.
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Password must be at most 72 bytes")
    return value


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

    _check_password = field_validator("password")(_password_fits_bcrypt)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    two_factor_enabled: bool = Field(validation_alias="totp_enabled", default=False)
    email_verified: bool = True
    bio: str | None = None
    avatar_url: str | None = None
    is_demo: bool = False


BIO_MAX = 300


class ProfileUpdate(BaseModel):
    bio: str | None = Field(default=None, max_length=BIO_MAX)


class EmailChange(BaseModel):
    new_email: EmailStr
    password: str


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)

    _check_password = field_validator("new_password")(_password_fits_bcrypt)


class PasswordConfirm(BaseModel):
    password: str


class TwoFactorSetup(BaseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str


class TwoFactorCode(BaseModel):
    code: str = Field(min_length=6, max_length=20)


class TwoFactorDisable(BaseModel):
    password: str
    code: str = Field(min_length=6, max_length=20)


class RecoveryCodes(BaseModel):
    recovery_codes: list[str]


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MovieOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    media_type: MediaType
    tmdb_id: int | None
    title: str
    year: int | None
    poster_url: str | None
    genres: list[str]
    runtime: int | None


class MovieSearchResult(BaseModel):
    tmdb_id: int
    media_type: MediaType
    title: str
    year: int | None
    poster_url: str | None
    # Copies already on your shelf (filled in for search and trending results).
    owned_count: int = 0


class InventoryItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    year: int | None = Field(default=None, ge=1880, le=2100)
    tmdb_id: int | None = None
    media_type: MediaType = "movie"
    poster_url: str | None = Field(default=None, max_length=500)
    format: DiscFormat = "dvd"
    condition: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=100)
    notes: str | None = None


class InventoryItemUpdate(BaseModel):
    format: DiscFormat | None = None
    condition: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=100)
    notes: str | None = None


class InventoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    format: DiscFormat
    condition: str | None
    location: str | None
    notes: str | None
    added_at: datetime
    movie: MovieOut


class InventoryPage(BaseModel):
    items: list[InventoryItemOut]
    # Discs matching the search, on every page.
    total: int
    # Pass as `after` to get the next page; None on the last page.
    next_cursor: str | None = None


class PhotoScanStatus(BaseModel):
    # False when the server has no Anthropic key: the photo button is hidden.
    enabled: bool
    daily_limit: int
    scans_left: int


class PhotoScanTitle(BaseModel):
    # The title as read off the case, e.g. "Heat".
    read_title: str
    # From the case's logo or band, when it shows one.
    format_guess: DiscFormat | None
    # The title it most likely is, and other plausible matches for "Not this one?".
    match: MovieSearchResult | None
    candidates: list[MovieSearchResult]
    # Copies of the matched title already on your shelf.
    owned_count: int


class PhotoScanResult(BaseModel):
    titles: list[PhotoScanTitle]
    scans_left: int


class PhotoScanJobOut(BaseModel):
    """A photo being read in the background. Ask again until status is "done" or "failed"."""

    id: str
    # "queued", "running", "done" or "failed".
    status: str
    scans_left: int
    # Set once status is "done".
    result: PhotoScanResult | None = None
    # Why it failed, safe to show; set once status is "failed".
    error: str | None = None


class ProfileStats(BaseModel):
    email: EmailStr
    member_since: datetime
    total_discs: int
    films: int
    tv_shows: int
    # Summed over films that have a runtime from TMDB. TV runtimes are per episode, so skipped.
    film_minutes: int
    added_this_month: int


class CastMemberOut(BaseModel):
    name: str
    character: str | None
    photo_url: str | None


class TitleDetails(BaseModel):
    overview: str | None
    tagline: str | None
    release_date: str | None
    cast: list[CastMemberOut]
    crew_label: str
    crew: list[str]
    seasons: int | None
    episodes: int | None
    backdrop_url: str | None = None


class InventoryItemDetails(BaseModel):
    item: InventoryItemOut
    # None when the title was typed in by hand, or TMDB could not be reached.
    details: TitleDetails | None
    details_error: str | None = None


class TitlePreview(BaseModel):
    """A film or show from TMDB, whether or not it is on the user's shelf."""

    tmdb_id: int
    media_type: MediaType
    title: str
    year: int | None
    poster_url: str | None
    genres: list[str]
    runtime: int | None
    details: TitleDetails
    owned_count: int


class ForgotPassword(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8)

    _check_password = field_validator("new_password")(_password_fits_bcrypt)


class VerifyEmail(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class ResendVerification(BaseModel):
    email: EmailStr


class DeleteAccount(BaseModel):
    password: str
    # Needed when two-factor authentication is on.
    code: str | None = Field(default=None, max_length=20)


class Message(BaseModel):
    message: str
