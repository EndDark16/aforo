"""Shared fixtures: a real PostgreSQL test database recreated once per pytest session.

The schema is created by the real Alembic migrations with the owner role, and the API talks
to it as ``aforo_app`` (no BYPASSRLS), exactly like production. Tables are truncated between
tests.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import asyncpg
import httpx
import pytest
from alembic import command
from alembic.config import Config

from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.db import Database
from app.main import create_app
from scripts.create_app_role import create_app_role

ADMIN_URL = os.environ.get("TEST_DATABASE_ADMIN_URL", "postgresql://aforo_owner:aforo_owner@localhost:5433/postgres")
TEST_DB = os.environ.get("TEST_DATABASE_NAME", "aforo_test")
# Roles are cluster-wide, so tests reuse the local development password of aforo_app.
APP_PASSWORD = os.environ.get("TEST_APP_DB_PASSWORD", "aforo_app_local")


def _with_db(url: str, name: str) -> str:
    base, _, _ = url.rpartition("/")
    return f"{base}/{name}"


OWNER_URL = _with_db(ADMIN_URL, TEST_DB)
APP_URL = OWNER_URL.replace(OWNER_URL.split("//", 1)[1].split("@", 1)[0], f"aforo_app:{APP_PASSWORD}", 1)

# Monday 2 March 2026, 12:00 UTC (07:00 in Bogotá).
# Placeholder secrets for the test app only: deliberately low-entropy, never used outside tests.
TEST_JWT_SECRET = "t" * 48
TEST_JOBS_SECRET = "j" * 32

T0 = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)

TABLES = (
    "notifications, outbox_events, audit_log, waitlist_entries, credit_ledger, bookings, credit_lots, purchases, "
    "packages, class_sessions, schedule_templates, class_types, refresh_tokens, studio_members, idempotency_keys, "
    "users, studios, job_runs"
)


def run_migrations(url: str, target: str = "head", *, downgrade: bool = False) -> None:
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "migrations"))
    cfg.attributes["url"] = url
    if downgrade:
        command.downgrade(cfg, target)
    else:
        command.upgrade(cfg, target)


async def _recreate_database() -> None:
    conn = await asyncpg.connect(ADMIN_URL)
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def database_ready() -> None:
    asyncio.run(_recreate_database())
    run_migrations(OWNER_URL)
    asyncio.run(create_app_role(OWNER_URL, APP_PASSWORD))


@pytest.fixture(scope="session")
async def db(database_ready: None) -> AsyncIterator[Database]:
    database = Database(APP_URL, pool_size=20)
    yield database
    await database.dispose()


async def truncate_all() -> None:
    conn = await asyncpg.connect(OWNER_URL)
    try:
        await conn.execute(f"TRUNCATE {TABLES} CASCADE")
    finally:
        await conn.close()


@pytest.fixture(autouse=True)
async def _clean(request: pytest.FixtureRequest) -> None:
    if "db" in request.fixturenames or "client" in request.fixturenames:
        await truncate_all()


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(T0)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        env="test",
        database_url=APP_URL,
        migrations_database_url=OWNER_URL,
        jwt_secret=TEST_JWT_SECRET,
        jobs_secret=TEST_JOBS_SECRET,
        demo_mode=True,
        cookie_secure=False,
        smtp_host=None,
        resend_api_key=None,
    )


@pytest.fixture
def app(settings: Settings, clock: FrozenClock, db: Database) -> Any:
    return create_app(settings, clock=clock, db=db, start_dispatcher=False)


@pytest.fixture
async def client(app: Any) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, client=("203.0.113.7", 50000))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


def new_key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}
