"""Idempotent sweeps triggered by the external cron (GitHub Actions)."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime

from app.core.clock import Clock
from app.core.db import Database
from app.core.logging import get_logger
from app.modules.attendance import service as attendance
from app.modules.credits import service as credits
from app.modules.jobs import repository
from app.modules.jobs.domain import E2E_SMOKE_SLUG, IDEMPOTENCY_TTL, JobName
from app.modules.jobs.schemas import JobRunOut
from app.modules.waitlist import service as waitlist

log = get_logger(__name__)

DemoReset = Callable[[], Awaitable[int]]


async def _studio_ids(db: Database) -> list[uuid.UUID]:
    async with db.tenant(None) as uow:
        return await repository.active_studio_ids(uow)


async def _expire_credits(db: Database, studio_id: uuid.UUID, now: datetime) -> int:
    async with db.tenant(studio_id) as uow:
        return await credits.expire_due_lots(uow, now)


async def _reminders(db: Database, studio_id: uuid.UUID, now: datetime) -> int:
    async with db.tenant(studio_id) as uow:
        return await credits.send_expiry_reminders(uow, now)


async def _purge_idempotency(db: Database, studio_id: uuid.UUID, now: datetime) -> int:
    async with db.tenant(studio_id) as uow:
        return await repository.purge_idempotency(uow, now - IDEMPOTENCY_TTL)


_PER_STUDIO: dict[JobName, Callable[[Database, uuid.UUID, datetime], Awaitable[int]]] = {
    JobName.EXPIRE_OFFERS: waitlist.expire_offers_for_studio,
    JobName.CLOSE_SESSIONS: attendance.close_due_sessions,
    JobName.EXPIRE_CREDITS: _expire_credits,
    JobName.CREDIT_EXPIRY_REMINDERS: _reminders,
    JobName.PURGE_IDEMPOTENCY: _purge_idempotency,
}


async def _execute(db: Database, name: JobName, now: datetime, demo_reset: DemoReset | None) -> int:
    if name is JobName.RESET_DEMO:
        if demo_reset is None:
            raise RuntimeError("Demo mode is disabled")
        return await demo_reset()
    if name is JobName.PURGE_E2E_SMOKE:
        async with db.tenant(None) as uow:
            return await repository.purge_studio(uow, E2E_SMOKE_SLUG)
    sweep = _PER_STUDIO[name]
    total = 0
    for studio_id in await _studio_ids(db):
        total += await sweep(db, studio_id, now)
    return total


async def run(db: Database, name: JobName, clock: Clock, *, demo_reset: DemoReset | None) -> JobRunOut:
    now = clock.now()
    async with db.tenant(None) as uow:
        run_id = await repository.start_run(uow, name.value, now)
    try:
        items = await _execute(db, name, now, demo_reset)
    except Exception as exc:
        async with db.tenant(None) as uow:
            await repository.finish_run(
                uow, run_id, status="failed", items=0, error=f"{type(exc).__name__}: {exc}"[:1000], now=clock.now()
            )
        log.exception("job.failed", job=name.value)
        raise
    async with db.tenant(None) as uow:
        await repository.finish_run(uow, run_id, status="succeeded", items=items, error=None, now=clock.now())
    log.info("job.finished", job=name.value, items=items)
    return JobRunOut(id=run_id, name=name.value, status="succeeded", items=items, started_at=now)


async def demo_activity(db: Database, since: datetime) -> dict[str, int]:
    async with db.tenant(None) as uow:
        return await repository.demo_activity(uow, since)
