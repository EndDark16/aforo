"""Create (or update) the ``aforo_app`` login role used by the API.

Runs with the owner connection (MIGRATIONS_DATABASE_URL). The role never owns tables and
never gets BYPASSRLS; table privileges and RLS policies come from the Alembic migrations.

Usage:
    uv run python -m scripts.create_app_role            # random password, printed once
    APP_DB_PASSWORD=... uv run python -m scripts.create_app_role --quiet
"""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import sys

import asyncpg

from app.core.config import get_settings, to_asyncpg_url

APP_ROLE = "aforo_app"


def _dsn(url: str) -> tuple[str, object]:
    async_url, connect_args = to_asyncpg_url(url)
    return async_url.replace("postgresql+asyncpg://", "postgresql://", 1), connect_args.get("ssl")


async def create_app_role(owner_url: str, password: str) -> None:
    dsn, ssl = _dsn(owner_url)
    conn = await asyncpg.connect(dsn, ssl=ssl)
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", APP_ROLE)
        quoted = password.replace("'", "''")
        if exists:
            await conn.execute(f"ALTER ROLE {APP_ROLE} LOGIN PASSWORD '{quoted}'")
        else:
            await conn.execute(f"CREATE ROLE {APP_ROLE} LOGIN NOBYPASSRLS PASSWORD '{quoted}'")
        bypass = await conn.fetchval("SELECT rolbypassrls FROM pg_roles WHERE rolname = $1", APP_ROLE)
        if bypass:
            raise RuntimeError(f"{APP_ROLE} must not have BYPASSRLS")
        database = await conn.fetchval("SELECT current_database()")
        await conn.execute(f'GRANT CONNECT ON DATABASE "{database}" TO {APP_ROLE}')
        await conn.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    finally:
        await conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true", help="do not print the password")
    args = parser.parse_args(argv)
    owner_url = get_settings().migrations_database_url
    if not owner_url:
        print("MIGRATIONS_DATABASE_URL is not set", file=sys.stderr)
        return 2
    password = os.environ.get("APP_DB_PASSWORD") or secrets.token_urlsafe(32)
    asyncio.run(create_app_role(owner_url, password))
    if not args.quiet and "APP_DB_PASSWORD" not in os.environ:
        print(f"Role {APP_ROLE} ready. Store this password now, it is not shown again:")
        print(password)
    else:
        print(f"Role {APP_ROLE} ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
