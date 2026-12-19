"""Catalog use cases: class types, weekly templates, schedule generation and session primitives."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.core.clock import Clock
from app.core.db import Database, UnitOfWork
from app.core.errors import AppError, not_found
from app.core.security import Principal
from app.modules.audit import service as audit
from app.modules.catalog import repository
from app.modules.catalog.domain import TemplateSpec, expand_templates, from_day_start
from app.modules.catalog.schemas import (
    ClassTypeIn,
    ClassTypeOut,
    ClassTypePatch,
    GenerateOut,
    SessionOut,
    TemplateIn,
    TemplateOut,
    TemplatePatch,
)
from app.modules.studios import service as studios


@dataclass(frozen=True, slots=True)
class SessionRow:
    id: uuid.UUID
    class_type_id: uuid.UUID
    coach_id: uuid.UUID | None
    starts_at: datetime
    ends_at: datetime
    capacity: int
    booked_count: int
    status: str
    attendance_taken: bool


def _session_row(row: Any) -> SessionRow:
    return SessionRow(
        id=row.id,
        class_type_id=row.class_type_id,
        coach_id=row.coach_id,
        starts_at=row.starts_at,
        ends_at=row.ends_at,
        capacity=row.capacity,
        booked_count=row.booked_count,
        status=row.status,
        attendance_taken=row.attendance_taken,
    )


def session_out(row: Any) -> SessionOut:
    data = dict(row._mapping)
    data["spots_left"] = max(row.capacity - row.booked_count, 0)
    return SessionOut.model_validate(data)


# ---------------------------------------------------------------- session primitives


async def lock_session(uow: UnitOfWork, session_id: uuid.UUID) -> SessionRow:
    row = await repository.lock_session(uow, session_id)
    if row is None:
        raise not_found("Session")
    return _session_row(row)


async def take_seat(uow: UnitOfWork, session_id: uuid.UUID) -> int | None:
    return await repository.take_seat(uow, session_id)


async def release_seat(uow: UnitOfWork, session_id: uuid.UUID) -> None:
    await repository.release_seat(uow, session_id)


async def update_session(uow: UnitOfWork, session_id: uuid.UUID, fields: dict[str, Any]) -> None:
    await repository.update_session(uow, session_id, fields)


async def get_session_out(uow: UnitOfWork, session_id: uuid.UUID) -> SessionOut:
    row = await repository.get_session(uow, session_id)
    if row is None:
        raise not_found("Session")
    return session_out(row)


async def list_session_outs(
    uow: UnitOfWork, *, start: datetime, end: datetime, coach_id: uuid.UUID | None = None
) -> list[SessionOut]:
    return [session_out(r) for r in await repository.list_sessions(uow, start=start, end=end, coach_id=coach_id)]


async def sessions_due_for_close(
    uow: UnitOfWork, now: datetime, close_after_minutes: int, limit: int = 200
) -> list[SessionRow]:
    rows = await repository.sessions_due_for_close(uow, now, close_after_minutes, limit)
    return [_session_row(r) for r in rows]


# ---------------------------------------------------------------- class types


def _type_out(row: Any) -> ClassTypeOut:
    return ClassTypeOut.model_validate(row._mapping)


async def list_types(db: Database, principal: Principal, *, include_inactive: bool) -> list[ClassTypeOut]:
    async with db.tenant(principal.studio_id) as uow:
        rows = await repository.list_types(uow, include_inactive=include_inactive and principal.role == "owner")
        return [_type_out(r) for r in rows]


async def get_type(db: Database, principal: Principal, type_id: uuid.UUID) -> ClassTypeOut:
    async with db.tenant(principal.studio_id) as uow:
        row = await repository.get_type(uow, type_id)
    if row is None:
        raise not_found("Class type")
    return _type_out(row)


async def create_type(db: Database, principal: Principal, data: ClassTypeIn) -> ClassTypeOut:
    async with db.tenant(principal.studio_id) as uow:
        out = _type_out(await repository.insert_type(uow, data.model_dump()))
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="class_type.created",
            entity="class_type",
            entity_id=out.id,
            after=out.model_dump(),
        )
        return out


async def update_type(db: Database, principal: Principal, type_id: uuid.UUID, data: ClassTypePatch) -> ClassTypeOut:
    fields = data.model_dump(exclude_unset=True)
    nullable = {"description"}
    if any(v is None and k not in nullable for k, v in fields.items()):
        raise AppError("VALIDATION_ERROR", "Fields cannot be null")
    async with db.tenant(principal.studio_id) as uow:
        before = await repository.get_type(uow, type_id)
        if before is None:
            raise not_found("Class type")
        if not fields:
            return _type_out(before)
        out = _type_out(await repository.update_type(uow, type_id, fields))
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="class_type.updated",
            entity="class_type",
            entity_id=type_id,
            before=_type_out(before).model_dump(),
            after=out.model_dump(),
        )
        return out


async def deactivate_type(db: Database, principal: Principal, type_id: uuid.UUID) -> None:
    async with db.tenant(principal.studio_id) as uow:
        if await repository.get_type(uow, type_id) is None:
            raise not_found("Class type")
        await repository.update_type(uow, type_id, {"active": False})
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="class_type.deactivated",
            entity="class_type",
            entity_id=type_id,
            after={"active": False},
        )


# ---------------------------------------------------------------- templates


async def list_templates(db: Database, principal: Principal) -> list[TemplateOut]:
    async with db.tenant(principal.studio_id) as uow:
        rows = await repository.list_templates(uow, include_inactive=True)
        return [TemplateOut.model_validate(r._mapping) for r in rows]


async def _template_out(uow: UnitOfWork, template_id: uuid.UUID) -> TemplateOut:
    for row in await repository.list_templates(uow, include_inactive=True):
        if row.id == template_id:
            return TemplateOut.model_validate(row._mapping)
    raise not_found("Schedule template")


async def get_template(db: Database, principal: Principal, template_id: uuid.UUID) -> TemplateOut:
    async with db.tenant(principal.studio_id) as uow:
        return await _template_out(uow, template_id)


async def create_template(db: Database, principal: Principal, data: TemplateIn) -> TemplateOut:
    async with db.tenant(principal.studio_id) as uow:
        ctype = await repository.get_type(uow, data.class_type_id)
        if ctype is None or not ctype.active:
            raise not_found("Class type")
        if data.coach_id is not None:
            await studios.require_staff(uow, data.coach_id)
        fields = data.model_dump()
        fields["capacity"] = data.capacity or ctype.default_capacity
        row = await repository.insert_template(uow, fields)
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="template.created",
            entity="schedule_template",
            entity_id=row.id,
            after=fields,
        )
        return await _template_out(uow, row.id)


async def update_template(
    db: Database, principal: Principal, template_id: uuid.UUID, data: TemplatePatch
) -> TemplateOut:
    fields = data.model_dump(exclude_unset=True)
    if any(v is None and k != "coach_id" for k, v in fields.items()):
        raise AppError("VALIDATION_ERROR", "Fields cannot be null")
    async with db.tenant(principal.studio_id) as uow:
        before = await repository.get_template(uow, template_id)
        if before is None:
            raise not_found("Schedule template")
        if fields.get("coach_id") is not None:
            await studios.require_staff(uow, fields["coach_id"])
        if fields:
            await repository.update_template(uow, template_id, fields)
            await audit.record(
                uow,
                actor_id=principal.user_id,
                action="template.updated",
                entity="schedule_template",
                entity_id=template_id,
                before=dict(before._mapping),
                after={**dict(before._mapping), **fields},
            )
        return await _template_out(uow, template_id)


async def deactivate_template(db: Database, principal: Principal, template_id: uuid.UUID) -> None:
    async with db.tenant(principal.studio_id) as uow:
        if await repository.get_template(uow, template_id) is None:
            raise not_found("Schedule template")
        await repository.update_template(uow, template_id, {"active": False})
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="template.deactivated",
            entity="schedule_template",
            entity_id=template_id,
            after={"active": False},
        )


async def generate_in_uow(
    uow: UnitOfWork,
    *,
    weeks: int,
    now: datetime,
    from_day_offset: int = 0,
    include_past: bool = False,
    dry_run: bool = False,
) -> GenerateOut:
    """Expand active templates into sessions. ``include_past`` is only used by the demo seed."""
    ctx = await studios.current(uow)
    rows = await repository.list_templates(uow, include_inactive=False)
    specs = [
        TemplateSpec(
            id=r.id,
            class_type_id=r.class_type_id,
            weekday=r.weekday,
            start_time=r.start_time,
            duration_min=r.duration_min,
            capacity=r.capacity,
            coach_id=r.coach_id,
        )
        for r in rows
        if r.type_active
    ]
    from_day = now.astimezone(ZoneInfo(ctx.timezone)).date() + timedelta(days=from_day_offset)
    not_before = from_day_start(from_day, ctx.timezone) if include_past else now
    occurrences = expand_templates(specs, from_day=from_day, weeks=weeks, timezone=ctx.timezone, not_before=not_before)
    to_day = from_day + timedelta(days=weeks * 7 - 1)
    if dry_run:
        if not occurrences:
            return GenerateOut(
                created=0, skipped_existing=0, from_date=from_day.isoformat(), to_date=to_day.isoformat()
            )
        existing = await repository.existing_occurrences(
            uow, min(o.starts_at for o in occurrences), max(o.starts_at for o in occurrences)
        )
        new = sum(1 for o in occurrences if (o.template_id, o.starts_at) not in existing)
        return GenerateOut(
            created=new,
            skipped_existing=len(occurrences) - new,
            from_date=from_day.isoformat(),
            to_date=to_day.isoformat(),
        )
    created = 0
    for occ in occurrences:
        inserted = await repository.insert_session(
            uow,
            {
                "class_type_id": occ.class_type_id,
                "template_id": occ.template_id,
                "coach_id": occ.coach_id,
                "starts_at": occ.starts_at,
                "ends_at": occ.ends_at,
                "capacity": occ.capacity,
            },
        )
        created += int(inserted)
    return GenerateOut(
        created=created,
        skipped_existing=len(occurrences) - created,
        from_date=from_day.isoformat(),
        to_date=to_day.isoformat(),
    )


async def generate(
    db: Database, principal: Principal, weeks: int, clock: Clock, *, dry_run: bool = False
) -> GenerateOut:
    async with db.tenant(principal.studio_id) as uow:
        out = await generate_in_uow(uow, weeks=weeks, now=clock.now(), dry_run=dry_run)
        if dry_run:
            return out
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="schedule.generated",
            entity="schedule",
            entity_id=None,
            after=out.model_dump(),
        )
        return out
