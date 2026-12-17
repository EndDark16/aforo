"""Container entry point: apply migrations, make sure the app role exists, start Uvicorn."""

from __future__ import annotations

import asyncio
import os

import uvicorn
from alembic import command
from alembic.config import Config

from app.core.config import get_settings
from scripts.create_app_role import create_app_role


def main() -> None:
    settings = get_settings()
    if settings.migrations_database_url:
        cfg = Config("alembic.ini")
        cfg.attributes["url"] = settings.migrations_database_url
        command.upgrade(cfg, "head")
        password = os.environ.get("APP_DB_PASSWORD")
        if password:
            asyncio.run(create_app_role(settings.migrations_database_url, password))
    uvicorn.run(
        "app.main:app_factory",
        factory=True,
        host="0.0.0.0",  # noqa: S104 - container must listen on all interfaces
        port=int(os.environ.get("PORT", "8000")),
        proxy_headers=True,
        forwarded_allow_ips="*",
        access_log=False,
    )


if __name__ == "__main__":
    main()
