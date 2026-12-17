from __future__ import annotations

import uuid
from typing import Any

from app.core.db import Database, UnitOfWork
from app.core.pagination import Page, clamp_limit, decode_cursor, encode_cursor
from app.core.security import Principal
from app.modules.audit import domain, repository
from app.modules.audit.schemas import AuditEntryOut


async def record(
    uow: UnitOfWork,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    entity: str,
    entity_id: uuid.UUID | None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """Append an audit row inside the caller's transaction."""
    b, a = domain.diff(before, after)
    await repository.insert(
        uow, actor_id=actor_id, action=action, entity=entity, entity_id=entity_id, before=b, after=a
    )


async def list_entries(
    db: Database, principal: Principal, *, cursor: str | None, limit: int | None, entity: str | None
) -> Page[AuditEntryOut]:
    size = clamp_limit(limit)
    async with db.tenant(principal.studio_id) as uow:
        rows = await repository.page(uow, limit=size, after=decode_cursor(cursor), entity=entity)
    items = [AuditEntryOut.model_validate(row._mapping) for row in rows[:size]]
    next_cursor = encode_cursor(rows[size - 1].created_at, rows[size - 1].id) if len(rows) > size else None
    return Page[AuditEntryOut](items=items, next_cursor=next_cursor)
