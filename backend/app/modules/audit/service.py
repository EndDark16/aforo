from __future__ import annotations

import uuid
from typing import Any

from app.core.db import Database, UnitOfWork
from app.core.pagination import Page, clamp_limit, decode_cursor, encode_cursor
from app.core.security import Principal
from app.modules.audit import domain, repository
from app.modules.audit.describe import KINDS, Context, describe
from app.modules.audit.schemas import AuditEntryOut, AuditPersonOut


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


def _entry(row: Any, timezone: str) -> AuditEntryOut:
    data = dict(row._mapping)
    ctx = Context(
        actor=data["actor_name"],
        actor_id=str(data["actor_id"]) if data["actor_id"] else None,
        subject=data["subject_name"],
        subject_id=str(data["subject_id"]) if data["subject_id"] else None,
        class_name=data["class_name"],
        starts_at=data["starts_at"],
        object_name=data["object_name"],
        timezone=timezone,
    )
    data["summary"] = describe(data["action"], data["before"], data["after"], ctx)
    return AuditEntryOut.model_validate(data)


async def list_entries(
    db: Database,
    principal: Principal,
    *,
    cursor: str | None,
    limit: int | None,
    entity: str | None,
    kind: str | None = None,
    person_id: uuid.UUID | None = None,
) -> Page[AuditEntryOut]:
    size = clamp_limit(limit)
    async with db.tenant(principal.studio_id) as uow:
        timezone = await uow.scalar("SELECT timezone FROM studios WHERE id = :sid", {"sid": principal.studio_id})
        rows = await repository.page(
            uow,
            limit=size,
            after=decode_cursor(cursor),
            entity=entity,
            prefixes=KINDS[kind] if kind else (),
            person_id=person_id,
        )
    items = [_entry(row, str(timezone)) for row in rows[:size]]
    next_cursor = encode_cursor(rows[size - 1].created_at, rows[size - 1].id) if len(rows) > size else None
    return Page[AuditEntryOut](items=items, next_cursor=next_cursor)


async def people(db: Database, principal: Principal) -> list[AuditPersonOut]:
    async with db.tenant(principal.studio_id) as uow:
        rows = await repository.people(uow)
    return [AuditPersonOut(id=r.id, full_name=r.full_name) for r in rows]
