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
    uow: UnitOfWork,
    *,
    limit: int,
    after: tuple[datetime, uuid.UUID] | None,
    entity: str | None,
    prefixes: tuple[str, ...] = (),
    person_id: uuid.UUID | None = None,
) -> list[Row[Any]]:
    clauses = ["TRUE"]
    params: dict[str, Any] = {"limit": limit + 1}
    if after is not None:
        clauses.append("(a.created_at, a.seq) < (:at, (SELECT seq FROM audit_log WHERE id = :aid))")
        params.update(at=after[0], aid=after[1])
    if entity:
        clauses.append("a.entity = :entity")
        params["entity"] = entity
    if prefixes:
        likes = []
        for i, prefix in enumerate(prefixes):
            likes.append(f"a.action LIKE :p{i}")
            params[f"p{i}"] = prefix.replace("_", "\\_") + ("%" if prefix.endswith(".") else "")
        clauses.append(f"({' OR '.join(likes)})")
    if person_id is not None:
        # Someone appears either as who acted or as who the action concerned.
        clauses.append("(a.actor_id = :person OR su.id = :person)")
        params["person"] = person_id
    return await uow.all(
        "SELECT a.id, a.created_at, a.action, a.entity, a.entity_id, a.before, a.after, "
        "a.actor_id, u.full_name AS actor_name, su.id AS subject_id, su.full_name AS subject_name, "
        "ct.name AS class_name, s.starts_at, coalesce(pk.name, ct.name) AS object_name "
        "FROM audit_log a LEFT JOIN users u ON u.id = a.actor_id "
        "LEFT JOIN bookings b ON a.entity = 'booking' AND b.id = a.entity_id "
        "LEFT JOIN waitlist_entries w ON a.entity = 'waitlist_entry' AND w.id = a.entity_id "
        "LEFT JOIN purchases p ON a.entity = 'purchase' AND p.id = a.entity_id "
        "LEFT JOIN schedule_templates t ON a.entity = 'schedule_template' AND t.id = a.entity_id "
        "LEFT JOIN class_sessions s ON s.id = coalesce(b.session_id, w.session_id, "
        "  CASE WHEN a.entity = 'session' THEN a.entity_id END) "
        "LEFT JOIN class_types ct ON ct.id = coalesce(s.class_type_id, t.class_type_id, "
        "  CASE WHEN a.entity = 'class_type' THEN a.entity_id END) "
        "LEFT JOIN packages pk ON a.entity = 'package' AND pk.id = a.entity_id "
        "LEFT JOIN users su ON su.id = coalesce(b.client_id, w.client_id, p.client_id, "
        "  CASE WHEN a.entity IN ('member', 'user') THEN a.entity_id END) "
        f"WHERE {' AND '.join(clauses)} ORDER BY a.created_at DESC, a.seq DESC LIMIT :limit",
        params,
    )


async def people(uow: UnitOfWork, limit: int = 200) -> list[Row[Any]]:
    """Everyone who acted in the log or was concerned by it, for the person filter."""
    return await uow.all(
        "SELECT DISTINCT x.id, x.full_name FROM ("
        " SELECT a.actor_id AS id FROM audit_log a WHERE a.actor_id IS NOT NULL"
        " UNION SELECT coalesce(b.client_id, w.client_id, p.client_id,"
        "   CASE WHEN a.entity IN ('member', 'user') THEN a.entity_id END)"
        " FROM audit_log a"
        " LEFT JOIN bookings b ON a.entity = 'booking' AND b.id = a.entity_id"
        " LEFT JOIN waitlist_entries w ON a.entity = 'waitlist_entry' AND w.id = a.entity_id"
        " LEFT JOIN purchases p ON a.entity = 'purchase' AND p.id = a.entity_id"
        ") ids JOIN users x ON x.id = ids.id ORDER BY x.full_name LIMIT :limit",
        {"limit": limit},
    )
