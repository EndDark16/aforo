from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from app.core.db import UnitOfWork

_TYPE_COLS = "id, name, description, default_capacity, duration_min, color, active, created_at"
_TPL_COLS = "id, class_type_id, weekday, start_time, coach_id, capacity, active, created_at"
_SESSION_COLS = (
    "id, class_type_id, template_id, coach_id, starts_at, ends_at, capacity, booked_count, "
    "status, attendance_taken, created_at"
)


def _sets(fields: dict[str, Any]) -> str:
    return ", ".join(f"{k} = :{k}" for k in fields)


# ------------------------------------------------------------------ class types


async def list_types(uow: UnitOfWork, *, include_inactive: bool) -> list[Row[Any]]:
    where = "" if include_inactive else "WHERE active"
    return await uow.all(f"SELECT {_TYPE_COLS} FROM class_types {where} ORDER BY name")


async def get_type(uow: UnitOfWork, type_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_TYPE_COLS} FROM class_types WHERE id = :id", {"id": type_id})


async def insert_type(uow: UnitOfWork, fields: dict[str, Any]) -> Row[Any]:
    return await uow.one(
        "INSERT INTO class_types (studio_id, name, description, default_capacity, duration_min, color) "
        f"VALUES (:sid, :name, :description, :default_capacity, :duration_min, :color) RETURNING {_TYPE_COLS}",
        {"sid": uow.studio_id, **fields},
    )


async def update_type(uow: UnitOfWork, type_id: uuid.UUID, fields: dict[str, Any]) -> Row[Any] | None:
    return await uow.first(
        f"UPDATE class_types SET {_sets(fields)} WHERE id = :id RETURNING {_TYPE_COLS}", {**fields, "id": type_id}
    )


# ------------------------------------------------------------------ schedule templates


async def list_templates(uow: UnitOfWork, *, include_inactive: bool) -> list[Row[Any]]:
    where = "" if include_inactive else "WHERE t.active"
    return await uow.all(
        "SELECT t.id, t.class_type_id, t.weekday, t.start_time, t.coach_id, t.capacity, t.active, t.created_at, "
        "ct.name AS class_name, ct.duration_min, ct.color, ct.active AS type_active, u.full_name AS coach_name "
        "FROM schedule_templates t JOIN class_types ct ON ct.id = t.class_type_id "
        f"LEFT JOIN users u ON u.id = t.coach_id {where} ORDER BY t.weekday, t.start_time"
    )


async def get_template(uow: UnitOfWork, template_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_TPL_COLS} FROM schedule_templates WHERE id = :id", {"id": template_id})


async def insert_template(uow: UnitOfWork, fields: dict[str, Any]) -> Row[Any]:
    return await uow.one(
        "INSERT INTO schedule_templates (studio_id, class_type_id, weekday, start_time, coach_id, capacity) "
        f"VALUES (:sid, :class_type_id, :weekday, :start_time, :coach_id, :capacity) RETURNING {_TPL_COLS}",
        {"sid": uow.studio_id, **fields},
    )


async def update_template(uow: UnitOfWork, template_id: uuid.UUID, fields: dict[str, Any]) -> Row[Any] | None:
    return await uow.first(
        f"UPDATE schedule_templates SET {_sets(fields)} WHERE id = :id RETURNING {_TPL_COLS}",
        {**fields, "id": template_id},
    )


# ------------------------------------------------------------------ sessions


async def insert_session(uow: UnitOfWork, fields: dict[str, Any]) -> bool:
    """Insert one generated session; ``False`` when it already existed (idempotent generation)."""
    row = await uow.first(
        "INSERT INTO class_sessions (studio_id, class_type_id, template_id, coach_id, starts_at, ends_at, capacity) "
        "VALUES (:sid, :class_type_id, :template_id, :coach_id, :starts_at, :ends_at, :capacity) "
        "ON CONFLICT (template_id, starts_at) DO NOTHING RETURNING id",
        {"sid": uow.studio_id, **fields},
    )
    return row is not None


async def existing_occurrences(uow: UnitOfWork, start: datetime, end: datetime) -> set[tuple[uuid.UUID, datetime]]:
    """(template, start) of the sessions already generated in a range, to preview a generation."""
    rows = await uow.all(
        "SELECT template_id, starts_at FROM class_sessions "
        "WHERE template_id IS NOT NULL AND starts_at >= :start AND starts_at <= :end",
        {"start": start, "end": end},
    )
    return {(r.template_id, r.starts_at) for r in rows}


async def list_sessions(
    uow: UnitOfWork, *, start: datetime, end: datetime, coach_id: uuid.UUID | None
) -> list[Row[Any]]:
    params: dict[str, Any] = {"start": start, "end": end}
    coach_clause = ""
    if coach_id is not None:
        coach_clause = "AND s.coach_id = :coach"
        params["coach"] = coach_id
    return await uow.all(
        "SELECT s.id, s.class_type_id, s.template_id, s.coach_id, s.starts_at, s.ends_at, s.capacity, "
        "s.booked_count, s.status, s.attendance_taken, s.created_at, "
        "ct.name AS class_name, ct.color, u.full_name AS coach_name "
        "FROM class_sessions s JOIN class_types ct ON ct.id = s.class_type_id "
        "LEFT JOIN users u ON u.id = s.coach_id "
        f"WHERE s.starts_at >= :start AND s.starts_at < :end {coach_clause} ORDER BY s.starts_at, ct.name",
        params,
    )


async def get_session(uow: UnitOfWork, session_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(
        "SELECT s.id, s.class_type_id, s.template_id, s.coach_id, s.starts_at, s.ends_at, s.capacity, "
        "s.booked_count, s.status, s.attendance_taken, s.created_at, "
        "ct.name AS class_name, ct.color, u.full_name AS coach_name "
        "FROM class_sessions s JOIN class_types ct ON ct.id = s.class_type_id "
        "LEFT JOIN users u ON u.id = s.coach_id WHERE s.id = :id",
        {"id": session_id},
    )


async def lock_session(uow: UnitOfWork, session_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_SESSION_COLS} FROM class_sessions WHERE id = :id FOR UPDATE", {"id": session_id})


async def take_seat(uow: UnitOfWork, session_id: uuid.UUID) -> int | None:
    """Rule 1: atomic conditional increment; ``None`` when the session is full or not open."""
    row = await uow.first(
        "UPDATE class_sessions SET booked_count = booked_count + 1 "
        "WHERE id = :id AND status = 'scheduled' AND booked_count < capacity RETURNING booked_count",
        {"id": session_id},
    )
    return None if row is None else int(row.booked_count)


async def release_seat(uow: UnitOfWork, session_id: uuid.UUID) -> None:
    await uow.execute("UPDATE class_sessions SET booked_count = booked_count - 1 WHERE id = :id", {"id": session_id})


async def update_session(uow: UnitOfWork, session_id: uuid.UUID, fields: dict[str, Any]) -> None:
    await uow.execute(f"UPDATE class_sessions SET {_sets(fields)} WHERE id = :id", {**fields, "id": session_id})


async def sessions_due_for_close(
    uow: UnitOfWork, now: datetime, close_after_minutes: int, limit: int
) -> list[Row[Any]]:
    return await uow.all(
        f"SELECT {_SESSION_COLS} FROM class_sessions "
        "WHERE status = 'scheduled' AND ends_at + make_interval(mins => :mins) <= :now "
        "ORDER BY ends_at LIMIT :limit FOR UPDATE SKIP LOCKED",
        {"now": now, "mins": close_after_minutes, "limit": limit},
    )
