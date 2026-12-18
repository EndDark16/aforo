"""Database engine and the transactional unit of work.

Every use case runs inside exactly one transaction opened by :meth:`Database.tenant`,
which pins the tenant with ``set_config('app.studio_id', :sid, true)`` so that
PostgreSQL Row Level Security only exposes that studio's rows.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import text
from sqlalchemy.engine import Result, Row
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from app.core.config import Settings, to_asyncpg_url

if TYPE_CHECKING:
    from app.core.clock import Clock


def _json_serializer(value: Any) -> str:
    return json.dumps(value, default=str)


def constraint_name(exc: BaseException) -> str | None:
    """Name of the violated constraint/index inside an SQLAlchemy DBAPIError, if any."""
    orig = getattr(exc, "orig", None)
    for candidate in (orig, getattr(orig, "__cause__", None)):
        name = getattr(candidate, "constraint_name", None)
        if isinstance(name, str):
            return name
    return None


def sqlstate(exc: BaseException) -> str | None:
    orig = getattr(exc, "orig", None)
    for candidate in (orig, getattr(orig, "__cause__", None)):
        code = getattr(candidate, "sqlstate", None)
        if isinstance(code, str):
            return code
    return None


class UnitOfWork:
    """A single database transaction bound to (at most) one studio."""

    def __init__(self, conn: AsyncConnection, studio_id: uuid.UUID | None, recorded_at: datetime | None = None) -> None:
        self.conn = conn
        self.studio_id = studio_id
        self.emitted_events = 0
        # When set, audit rows carry this time instead of the database clock (demo history).
        self.recorded_at = recorded_at

    async def execute(self, sql: str, params: Mapping[str, Any] | None = None) -> Result[Any]:
        return await self.conn.execute(text(sql), dict(params or {}))

    async def one(self, sql: str, params: Mapping[str, Any] | None = None) -> Row[Any]:
        return (await self.execute(sql, params)).one()

    async def first(self, sql: str, params: Mapping[str, Any] | None = None) -> Row[Any] | None:
        return (await self.execute(sql, params)).first()

    async def all(self, sql: str, params: Mapping[str, Any] | None = None) -> list[Row[Any]]:
        return list((await self.execute(sql, params)).all())

    async def scalar(self, sql: str, params: Mapping[str, Any] | None = None) -> Any:
        return (await self.execute(sql, params)).scalar()

    async def set_studio(self, studio_id: uuid.UUID) -> None:
        """Switch the RLS tenant for the rest of this transaction."""
        await self.conn.execute(text("SELECT set_config('app.studio_id', :sid, true)"), {"sid": str(studio_id)})
        self.studio_id = studio_id

    async def emit(self, event_type: str, payload: Mapping[str, Any]) -> None:
        """Write a side effect into the transactional outbox."""
        if self.studio_id is None:
            raise RuntimeError("emit() requires a studio context")
        await self.execute(
            "INSERT INTO outbox_events (studio_id, type, payload) VALUES (:sid, :type, CAST(:payload AS jsonb))",
            {"sid": self.studio_id, "type": event_type, "payload": _json_serializer(payload)},
        )
        self.emitted_events += 1


class Database:
    def __init__(self, url: str, *, pool_size: int = 10, echo: bool = False) -> None:
        async_url, connect_args = to_asyncpg_url(url)
        self.engine: AsyncEngine = create_async_engine(
            async_url,
            pool_size=pool_size,
            max_overflow=pool_size,
            pool_pre_ping=True,
            pool_recycle=300,
            echo=echo,
            connect_args=connect_args,
            json_serializer=_json_serializer,
        )
        self.outbox_signal = asyncio.Event()
        self.clock: Clock | None = None

    def with_clock(self, clock: Clock) -> Database:
        """The same engine, but audit rows record ``clock.now()``: the demo seed replays the past."""
        view = object.__new__(Database)
        view.__dict__.update(self.__dict__)
        view.clock = clock
        return view

    @classmethod
    def from_settings(cls, settings: Settings) -> Database:
        return cls(settings.database_url, pool_size=settings.db_pool_size)

    @asynccontextmanager
    async def tenant(self, studio_id: uuid.UUID | None) -> AsyncIterator[UnitOfWork]:
        """Open one transaction; commit on success, roll back on any exception."""
        async with self.engine.begin() as conn:
            uow = UnitOfWork(conn, None, self.clock.now() if self.clock is not None else None)
            if studio_id is not None:
                await uow.set_studio(studio_id)
            yield uow
        if uow.emitted_events:
            self.outbox_signal.set()

    async def dispose(self) -> None:
        await self.engine.dispose()
