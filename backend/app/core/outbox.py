"""Transactional outbox dispatcher running inside the API process.

Events are claimed in batches with ``FOR UPDATE SKIP LOCKED`` (through the
``app_claim_outbox`` SECURITY DEFINER function, because claiming spans tenants), handled
one by one inside a savepoint with the event's studio pinned for RLS, and marked
``processed_at``. Failures are retried with exponential backoff up to ``MAX_ATTEMPTS``.
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from app.core.clock import Clock
from app.core.db import Database, UnitOfWork
from app.core.logging import get_logger

MAX_ATTEMPTS = 8
BASE_BACKOFF_SECONDS = 5

log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class OutboxEvent:
    id: uuid.UUID
    studio_id: uuid.UUID
    type: str
    payload: Mapping[str, Any]
    attempts: int


EventHandler = Callable[[UnitOfWork, OutboxEvent], Awaitable[None]]


def backoff(attempts: int) -> timedelta:
    """Exponential backoff: 5s, 10s, 20s, ... capped at one hour."""
    return timedelta(seconds=min(BASE_BACKOFF_SECONDS * 2 ** (attempts - 1), 3600))


class OutboxDispatcher:
    def __init__(
        self,
        db: Database,
        clock: Clock,
        handler: EventHandler,
        *,
        batch_size: int = 20,
        poll_seconds: float = 5.0,
    ) -> None:
        self.db = db
        self.clock = clock
        self.handler = handler
        self.batch_size = batch_size
        self.poll_seconds = poll_seconds
        self._task: asyncio.Task[None] | None = None
        self._stopping = False

    async def run_once(self) -> int:
        """Claim and process one batch. Returns the number of events claimed."""
        now = self.clock.now()
        async with self.db.tenant(None) as uow:
            rows = await uow.all(
                "SELECT id, studio_id, type, payload, attempts FROM app_claim_outbox(:limit, :now)",
                {"limit": self.batch_size, "now": now},
            )
            for row in rows:
                event = OutboxEvent(row.id, row.studio_id, row.type, row.payload, row.attempts)
                await uow.set_studio(event.studio_id)
                try:
                    async with uow.conn.begin_nested():
                        await self.handler(uow, event)
                except Exception as exc:  # noqa: BLE001 - any handler failure is retried
                    await self._record_failure(uow, event, exc)
                else:
                    await uow.execute(
                        "UPDATE outbox_events SET processed_at = :now, attempts = attempts + 1, "
                        "last_error = NULL WHERE id = :id",
                        {"now": now, "id": event.id},
                    )
        return len(rows)

    async def _record_failure(self, uow: UnitOfWork, event: OutboxEvent, exc: Exception) -> None:
        attempts = event.attempts + 1
        error = f"{type(exc).__name__}: {exc}"[:1000]
        now = self.clock.now()
        if attempts >= MAX_ATTEMPTS:
            await uow.execute(
                "UPDATE outbox_events SET attempts = :a, failed_at = :now, last_error = :err WHERE id = :id",
                {"a": attempts, "now": now, "err": error, "id": event.id},
            )
            log.error("outbox.event_failed", event_id=str(event.id), type=event.type, error=error)
        else:
            await uow.execute(
                "UPDATE outbox_events SET attempts = :a, available_at = :at, last_error = :err WHERE id = :id",
                {"a": attempts, "at": now + backoff(attempts), "err": error, "id": event.id},
            )
            log.warning("outbox.event_retry", event_id=str(event.id), attempts=attempts, error=error)

    async def drain(self, max_batches: int = 100) -> int:
        """Process until no due events remain (used by tests and scripts)."""
        total = 0
        for _ in range(max_batches):
            claimed = await self.run_once()
            total += claimed
            if claimed == 0:
                break
        return total

    async def _loop(self) -> None:
        signal = self.db.outbox_signal
        while not self._stopping:
            # Clear before claiming so a commit that lands mid-batch still wakes us up.
            signal.clear()
            try:
                claimed = await self.run_once()
            except Exception:
                log.exception("outbox.loop_error")
                claimed = 0
            if claimed >= self.batch_size:
                continue
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(signal.wait(), timeout=self.poll_seconds)

    def start(self) -> None:
        if self._task is None:
            self._stopping = False
            self._task = asyncio.create_task(self._loop(), name="outbox-dispatcher")

    async def stop(self) -> None:
        self._stopping = True
        self.db.outbox_signal.set()
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
