"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_SSL_PARAMS = {"sslmode", "channel_binding", "ssl"}


def to_asyncpg_url(url: str) -> tuple[str, dict[str, object]]:
    """Convert a libpq-style URL into an SQLAlchemy asyncpg URL plus connect args.

    asyncpg does not understand ``sslmode``/``channel_binding`` as query parameters,
    so they are stripped and translated into the ``ssl`` connect argument.
    """
    parts = urlsplit(url)
    scheme = "postgresql+asyncpg"
    query = dict(parse_qsl(parts.query))
    sslmode = query.get("sslmode") or query.get("ssl")
    remaining = {k: v for k, v in query.items() if k not in _SSL_PARAMS}
    connect_args: dict[str, object] = {}
    if sslmode in {"require", "verify-ca", "verify-full", "true"}:
        connect_args["ssl"] = "require" if sslmode in {"require", "true"} else sslmode
    new = urlunsplit((scheme, parts.netloc, parts.path, urlencode(remaining), parts.fragment))
    return new, connect_args


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: Literal["local", "test", "production"] = "local"
    database_url: str = "postgresql://aforo_app:aforo_app@localhost:5433/aforo"
    migrations_database_url: str | None = None
    jwt_secret: str = Field(default="dev-only-insecure-secret-change-me-please-0123456789", min_length=32)
    jobs_secret: str = Field(default="dev-only-jobs-secret-change-me", min_length=16)
    demo_mode: bool = False
    frontend_origin: str = "http://localhost:3000"
    sentry_dsn: str | None = None
    resend_api_key: str | None = None
    email_from: str = "Aforo <no-reply@aforo.local>"
    smtp_host: str | None = None
    smtp_port: int = 1025
    cookie_secure: bool = True
    trust_proxy: bool = False
    # Per-IP budget for login, register and refresh (section 9.7). Only test environments where
    # every browser shares one IP (end-to-end runs) should raise it.
    auth_rate_limit_per_minute: int = Field(default=10, ge=1)
    # Commit being served, so the post-deploy smoke test knows the new version is live.
    # Render sets RENDER_GIT_COMMIT on every deploy.
    git_commit: str = Field(default="dev", validation_alias=AliasChoices("GIT_COMMIT", "RENDER_GIT_COMMIT"))
    log_level: str = "INFO"
    db_pool_size: int = 10
    outbox_poll_seconds: float = 5.0

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
