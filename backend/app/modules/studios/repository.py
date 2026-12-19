from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from app.core.db import UnitOfWork

_STUDIO_COLS = "id, name, slug, timezone, policies, active, created_at"
_MEMBER_COLS = "id, studio_id, user_id, role, blocked_until, active, is_demo, created_at"


async def find_by_slug(uow: UnitOfWork, slug: str) -> Row[Any] | None:
    return await uow.first("SELECT id, name, timezone, active FROM app_find_studio_by_slug(:slug)", {"slug": slug})


async def get_current(uow: UnitOfWork) -> Row[Any] | None:
    return await uow.first(f"SELECT {_STUDIO_COLS} FROM studios WHERE id = app_current_studio()")


async def insert(
    uow: UnitOfWork, *, studio_id: uuid.UUID, name: str, slug: str, timezone: str, policies: dict[str, Any]
) -> Row[Any]:
    return await uow.one(
        "INSERT INTO studios (id, name, slug, timezone, policies) "
        "VALUES (:id, :name, :slug, :tz, CAST(:policies AS jsonb)) "
        f"RETURNING {_STUDIO_COLS}",
        {"id": studio_id, "name": name, "slug": slug, "tz": timezone, "policies": json.dumps(policies)},
    )


async def update(uow: UnitOfWork, fields: dict[str, Any]) -> Row[Any]:
    sets = []
    params: dict[str, Any] = {}
    for key, value in fields.items():
        if key == "policies":
            sets.append("policies = CAST(:policies AS jsonb)")
            params["policies"] = json.dumps(value)
        else:
            sets.append(f"{key} = :{key}")
            params[key] = value
    return await uow.one(
        f"UPDATE studios SET {', '.join(sets)} WHERE id = app_current_studio() RETURNING {_STUDIO_COLS}",
        params,
    )


async def get_member(uow: UnitOfWork, user_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_MEMBER_COLS} FROM studio_members WHERE user_id = :uid", {"uid": user_id})


async def lock_member(uow: UnitOfWork, user_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(
        f"SELECT {_MEMBER_COLS} FROM studio_members WHERE user_id = :uid FOR UPDATE", {"uid": user_id}
    )


async def insert_member(uow: UnitOfWork, *, user_id: uuid.UUID, role: str, is_demo: bool) -> Row[Any]:
    return await uow.one(
        "INSERT INTO studio_members (studio_id, user_id, role, is_demo) "
        f"VALUES (:sid, :uid, :role, :demo) RETURNING {_MEMBER_COLS}",
        {"sid": uow.studio_id, "uid": user_id, "role": role, "demo": is_demo},
    )


async def update_member(uow: UnitOfWork, user_id: uuid.UUID, fields: dict[str, Any]) -> Row[Any] | None:
    sets = ", ".join(f"{k} = :{k}" for k in fields)
    return await uow.first(
        f"UPDATE studio_members SET {sets} WHERE user_id = :uid RETURNING {_MEMBER_COLS}",
        {**fields, "uid": user_id},
    )


async def list_members(
    uow: UnitOfWork,
    *,
    role: str,
    search: str | None,
    limit: int,
    after: tuple[datetime, uuid.UUID] | None,
) -> list[Row[Any]]:
    clauses = ["m.role = :role"]
    params: dict[str, Any] = {"role": role, "limit": limit + 1}
    if search:
        clauses.append("(u.full_name ILIKE :q OR u.email ILIKE :q OR coalesce(u.phone, '') ILIKE :q)")
        params["q"] = f"%{search.replace('%', '').replace('_', '')}%"
    if after is not None:
        clauses.append("(m.created_at, m.id) > (:at, :mid)")
        params.update(at=after[0], mid=after[1])
    return await uow.all(
        "SELECT m.id, m.user_id, m.role, m.blocked_until, m.active, m.is_demo, m.created_at, "
        "u.full_name, u.email, u.phone "
        "FROM studio_members m JOIN users u ON u.id = m.user_id "
        f"WHERE {' AND '.join(clauses)} ORDER BY m.created_at, m.id LIMIT :limit",
        params,
    )


async def member_with_user(uow: UnitOfWork, user_id: uuid.UUID, role: str) -> Row[Any] | None:
    return await uow.first(
        "SELECT m.id, m.user_id, m.role, m.blocked_until, m.active, m.is_demo, m.created_at, "
        "u.full_name, u.email, u.phone "
        "FROM studio_members m JOIN users u ON u.id = m.user_id "
        "WHERE m.user_id = :uid AND m.role = :role",
        {"uid": user_id, "role": role},
    )


def _like_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def search_public(uow: UnitOfWork, query: str, limit: int) -> list[Row[Any]]:
    """Active studios whose name contains, or whose slug starts with, the query (no tenant needed)."""
    return await uow.all(
        "SELECT name, slug FROM app_search_studios(:q, :limit)", {"q": _like_escape(query.strip()), "limit": limit}
    )


async def public_by_slug(uow: UnitOfWork, slug: str) -> Row[Any] | None:
    return await uow.first(
        "SELECT name, lower(:slug) AS slug FROM app_find_studio_by_slug(:slug) WHERE active", {"slug": slug}
    )


async def user_studio_count(uow: UnitOfWork, user_id: uuid.UUID) -> int:
    return int(await uow.scalar("SELECT app_user_studio_count(:uid)", {"uid": user_id}))


async def client_summaries(uow: UnitOfWork, user_ids: list[uuid.UUID], now: datetime) -> dict[uuid.UUID, Row[Any]]:
    """Usable credits, the next expiry and the last class attended, per client."""
    if not user_ids:
        return {}
    rows = await uow.all(
        "SELECT m.user_id, "
        "(SELECT coalesce(sum(l.remaining), 0) FROM credit_lots l "
        " WHERE l.client_id = m.user_id AND l.remaining > 0 AND l.expires_at > :now) AS credits_available, "
        "(SELECT min(l.expires_at) FROM credit_lots l "
        " WHERE l.client_id = m.user_id AND l.remaining > 0 AND l.expires_at > :now) AS next_expiry, "
        "(SELECT max(s.starts_at) FROM bookings b JOIN class_sessions s ON s.id = b.session_id "
        " WHERE b.client_id = m.user_id AND b.status = 'attended') AS last_visit "
        "FROM studio_members m WHERE m.role = 'client' AND m.user_id = ANY(:ids)",
        {"ids": user_ids, "now": now},
    )
    return {r.user_id: r for r in rows}
