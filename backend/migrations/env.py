"""Alembic environment: runs migrations with the owner role (MIGRATIONS_DATABASE_URL)."""

from __future__ import annotations

import asyncio
import os

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings, to_asyncpg_url

config = context.config


def _url() -> str:
    explicit = config.attributes.get("url") or os.environ.get("MIGRATIONS_DATABASE_URL")
    if explicit:
        return str(explicit)
    settings = get_settings()
    if not settings.migrations_database_url:
        raise RuntimeError("MIGRATIONS_DATABASE_URL is not set")
    return settings.migrations_database_url


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=None, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


async def _run_async() -> None:
    url, connect_args = to_asyncpg_url(_url())
    engine = create_async_engine(url, poolclass=pool.NullPool, connect_args=connect_args)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Offline migrations are not supported")

existing = config.attributes.get("connection")
if existing is not None:
    _run(existing)
else:
    asyncio.run(_run_async())
