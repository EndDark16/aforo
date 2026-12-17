from __future__ import annotations

import uuid
from datetime import datetime

from app.core.db import UnitOfWork


async def active_studio_ids(uow: UnitOfWork) -> list[uuid.UUID]:
    rows = await uow.all("SELECT app_active_studio_ids() AS id")
    return [r.id for r in rows]


async def start_run(uow: UnitOfWork, name: str, now: datetime) -> uuid.UUID:
    row = await uow.one(
        "INSERT INTO job_runs (name, started_at) VALUES (:name, :now) RETURNING id", {"name": name, "now": now}
    )
    run_id: uuid.UUID = row.id
    return run_id


async def finish_run(
    uow: UnitOfWork, run_id: uuid.UUID, *, status: str, items: int, error: str | None, now: datetime
) -> None:
    await uow.execute(
        "UPDATE job_runs SET finished_at = :now, status = :st, items = :items, error = :err WHERE id = :id",
        {"now": now, "st": status, "items": items, "err": error, "id": run_id},
    )


async def purge_idempotency(uow: UnitOfWork, before: datetime) -> int:
    rows = await uow.all("DELETE FROM idempotency_keys WHERE created_at < :before RETURNING id", {"before": before})
    return len(rows)


async def recent_runs(uow: UnitOfWork, limit: int) -> list[dict[str, object]]:
    rows = await uow.all(
        "SELECT id, name, started_at, finished_at, status, items, error FROM job_runs "
        "ORDER BY started_at DESC LIMIT :limit",
        {"limit": limit},
    )
    return [dict(r._mapping) for r in rows]
