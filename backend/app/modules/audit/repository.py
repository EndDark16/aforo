from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from app.core.db import UnitOfWork


async def insert(
    uow: UnitOfWork,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    entity: str,
    entity_id: uuid.UUID | None,
    before: Any,
    after: Any,
) -> None:
    await uow.execute(
        "INSERT INTO audit_log (studio_id, actor_id, action, entity, entity_id, before, after, created_at) "
        "VALUES (:sid, :actor, :action, :entity, :eid, CAST(:before AS jsonb), CAST(:after AS jsonb), "
        "coalesce(CAST(:at AS timestamptz), now()))",
        {
            "sid": uow.studio_id,
            "at": uow.recorded_at,
            "actor": actor_id,
            "action": action,
            "entity": entity,
            "eid": entity_id,
            "before": None if before is None else json.dumps(before),
            "after": None if after is None else json.dumps(after),
        },
    )


async def page(
    uow: UnitOfWork, *, limit: int, after: tuple[datetime, uuid.UUID] | None, entity: str | None
) -> list[Row[Any]]:
    clauses = ["TRUE"]
    params: dict[str, Any] = {"limit": limit + 1}
    if after is not None:
        clauses.append("(a.created_at, a.seq) < (:at, (SELECT seq FROM audit_log WHERE id = :aid))")
        params.update(at=after[0], aid=after[1])
    if entity:
        clauses.append("a.entity = :entity")
        params["entity"] = entity
    return await uow.all(
        "SELECT a.id, a.created_at, a.action, a.entity, a.entity_id, a.before, a.after, "
        "a.actor_id, u.full_name AS actor_name "
        "FROM audit_log a LEFT JOIN users u ON u.id = a.actor_id "
        f"WHERE {' AND '.join(clauses)} ORDER BY a.created_at DESC, a.seq DESC LIMIT :limit",
        params,
    )
