from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "change-me-in-production"


class Settings(BaseSettings):
    """App configuration, read from environment variables or a .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite:///./dvd.db"
    secret_key: str = DEFAULT_SECRET_KEY
    access_token_expire_minutes: int = 60 * 24
    tmdb_api_key: str = ""
    # Reading titles off a photo of disc spines (Claude). Without a key the photo button is
    # hidden. Every photo is billed to this key, so each user gets a daily allowance.
    anthropic_api_key: str = ""
    photo_scan_model: str = "claude-opus-5-5"
    photo_scans_per_day: int = 20
    # "Try the demo" accounts (app/demo.py): on or off, and their smaller photo allowance.
    demo_enabled: bool = True
    demo_photo_scans: int = 3
    # Photos read at the same time (each takes 10 s or more); more wait their turn in a queue.
    photo_scan_workers: int = 2
    # Limits on how often one IP address or user may call sensitive or costly endpoints.
    rate_limits_enabled: bool = True
    # The header holding the visitor's real IP address, if your host sets one you trust (e.g.
    # "CF-Connecting-IP"). Otherwise see app/ratelimit.py client_ip() for how it's worked out.
    client_ip_header: str = ""
    cors_origins: str = "http://localhost:5173"
    # The site's public address, used in links inside emails (password reset), e.g.
    # https://neverdisc.onrender.com. Required in production so links can't be pointed elsewhere.
    app_url: str = ""
    # Outgoing email: one of the Gmail API (the three gmail_* values; get the refresh token with
    # scripts/gmail_token.py), brevo_api_key or resend_api_key (all over HTTPS, so they work
    # where mail ports are blocked, e.g. Render's free plan), or smtp_host. None: emails go to
    # the log in development. See app/mailer.py for which wins.
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_refresh_token: str = ""
    brevo_api_key: str = ""
    resend_api_key: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    # Who the email is from, e.g. "NeverDisc <no-reply@yourdomain.com>".
    mail_from: str = ""
    # Folder holding the built frontend. Only present in the production image.
    static_dir: str = "static"

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        # Hosting providers hand out "postgres://" or "postgresql://" URLs.
        # SQLAlchemy needs to be told which driver to use.
        if value.startswith("postgres://"):
            value = "postgresql://" + value.removeprefix("postgres://")
        if value.startswith("postgresql://"):
            value = "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value

    @model_validator(mode="after")
    def require_real_secret_in_production(self) -> "Settings":
        if self.app_env == "production" and self.secret_key == DEFAULT_SECRET_KEY:
            raise ValueError("Set SECRET_KEY to a long random value before running in production")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
