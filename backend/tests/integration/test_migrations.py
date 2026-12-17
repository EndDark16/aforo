"""Migrations apply, roll back and re-apply cleanly on an empty database."""

from __future__ import annotations

import asyncio

import asyncpg

from tests.conftest import ADMIN_URL, _with_db, run_migrations

SCRATCH_DB = "aforo_migrations_test"


async def _reset(name: str) -> None:
    conn = await asyncpg.connect(ADMIN_URL)
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{name}"')
    finally:
        await conn.close()


async def _drop(name: str) -> None:
    conn = await asyncpg.connect(ADMIN_URL)
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    finally:
        await conn.close()


async def _public_tables(url: str) -> set[str]:
    conn = await asyncpg.connect(url)
    try:
        rows = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    finally:
        await conn.close()
    return {r["tablename"] for r in rows}


def test_migrations_upgrade_downgrade_upgrade() -> None:
    url = _with_db(ADMIN_URL, SCRATCH_DB)
    asyncio.run(_reset(SCRATCH_DB))
    try:
        run_migrations(url)
        tables = asyncio.run(_public_tables(url))
        assert {"studios", "bookings", "credit_ledger", "idempotency_keys", "alembic_version"} <= tables
        run_migrations(url, "base", downgrade=True)
        assert asyncio.run(_public_tables(url)) == {"alembic_version"}
        run_migrations(url)
        assert asyncio.run(_public_tables(url)) == tables
    finally:
        asyncio.run(_drop(SCRATCH_DB))
