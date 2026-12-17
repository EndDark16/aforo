from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from app.core.db import UnitOfWork

_COLS = "id, session_id, client_id, position, status, offer_expires_at, created_at"


async def active_for(
    uow: UnitOfWork, session_id: uuid.UUID, client_id: uuid.UUID, *, lock: bool = False
) -> Row[Any] | None:
    suffix = " FOR UPDATE" if lock else ""
    return await uow.first(
        f"SELECT {_COLS} FROM waitlist_entries WHERE session_id = :s AND client_id = :c "
        f"AND status IN ('waiting', 'offered'){suffix}",
        {"s": session_id, "c": client_id},
    )


async def next_position(uow: UnitOfWork, session_id: uuid.UUID) -> int:
    value = await uow.scalar(
        "SELECT coalesce(max(position), 0) + 1 FROM waitlist_entries WHERE session_id = :s", {"s": session_id}
    )
    return int(value)


async def insert(
    uow: UnitOfWork, *, session_id: uuid.UUID, client_id: uuid.UUID, position: int, now: datetime
) -> Row[Any]:
    return await uow.one(
        "INSERT INTO waitlist_entries (studio_id, session_id, client_id, position, created_at) "
        f"VALUES (:sid, :s, :c, :p, :now) RETURNING {_COLS}",
        {"sid": uow.studio_id, "s": session_id, "c": client_id, "p": position, "now": now},
    )


async def get(uow: UnitOfWork, entry_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_COLS} FROM waitlist_entries WHERE id = :id", {"id": entry_id})


async def lock(uow: UnitOfWork, entry_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_COLS} FROM waitlist_entries WHERE id = :id FOR UPDATE", {"id": entry_id})


async def first_waiting(uow: UnitOfWork, session_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(
        f"SELECT {_COLS} FROM waitlist_entries WHERE session_id = :s AND status = 'waiting' "
        "ORDER BY position LIMIT 1 FOR UPDATE",
        {"s": session_id},
    )


async def set_status(
    uow: UnitOfWork, entry_id: uuid.UUID, status: str, offer_expires_at: datetime | None = None
) -> None:
    await uow.execute(
        "UPDATE waitlist_entries SET status = :st, offer_expires_at = :exp WHERE id = :id",
        {"st": status, "exp": offer_expires_at, "id": entry_id},
    )


async def lock_active_for_session(uow: UnitOfWork, session_id: uuid.UUID) -> list[Row[Any]]:
    return await uow.all(
        f"SELECT {_COLS} FROM waitlist_entries WHERE session_id = :s AND status IN ('waiting', 'offered') "
        "ORDER BY position FOR UPDATE",
        {"s": session_id},
    )


async def lock_expired_offers(uow: UnitOfWork, session_id: uuid.UUID, now: datetime) -> list[Row[Any]]:
    return await uow.all(
        f"SELECT {_COLS} FROM waitlist_entries WHERE session_id = :s AND status = 'offered' "
        "AND offer_expires_at <= :now ORDER BY position FOR UPDATE",
        {"s": session_id, "now": now},
    )


async def sessions_with_expired_offers(uow: UnitOfWork, now: datetime, limit: int) -> list[uuid.UUID]:
    rows = await uow.all(
        "SELECT DISTINCT session_id FROM waitlist_entries WHERE status = 'offered' AND offer_expires_at <= :now "
        "LIMIT :limit",
        {"now": now, "limit": limit},
    )
    return [r.session_id for r in rows]


async def for_session(uow: UnitOfWork, session_id: uuid.UUID) -> list[Row[Any]]:
    return await uow.all(
        "SELECT w.id, w.client_id, w.position, w.status, w.offer_expires_at, w.created_at, "
        "u.full_name AS client_name FROM waitlist_entries w JOIN users u ON u.id = w.client_id "
        "WHERE w.session_id = :s AND w.status IN ('waiting', 'offered') ORDER BY w.position",
        {"s": session_id},
    )


async def counts_for_sessions(uow: UnitOfWork, session_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not session_ids:
        return {}
    rows = await uow.all(
        "SELECT session_id, count(*) AS n FROM waitlist_entries "
        "WHERE session_id = ANY(:ids) AND status = 'waiting' GROUP BY session_id",
        {"ids": session_ids},
    )
    return {r.session_id: int(r.n) for r in rows}


async def flags_for_client(
    uow: UnitOfWork, client_id: uuid.UUID, session_ids: list[uuid.UUID]
) -> dict[uuid.UUID, Row[Any]]:
    if not session_ids:
        return {}
    rows = await uow.all(
        "SELECT w.session_id, w.id, w.status, w.offer_expires_at, "
        "(SELECT count(*) FROM waitlist_entries o WHERE o.session_id = w.session_id "
        " AND o.status = 'waiting' AND o.position <= w.position) AS queue_position "
        "FROM waitlist_entries w WHERE w.client_id = :c AND w.session_id = ANY(:ids) "
        "AND w.status IN ('waiting', 'offered')",
        {"c": client_id, "ids": session_ids},
    )
    return {r.session_id: r for r in rows}


async def for_client(uow: UnitOfWork, client_id: uuid.UUID, now: datetime) -> list[Row[Any]]:
    return await uow.all(
        "SELECT w.id, w.session_id, w.status, w.offer_expires_at, w.position, w.created_at, "
        "(SELECT count(*) FROM waitlist_entries o WHERE o.session_id = w.session_id "
        " AND o.status = 'waiting' AND o.position <= w.position) AS queue_position, "
        "s.starts_at, s.ends_at, ct.name AS class_name, ct.color, u.full_name AS coach_name "
        "FROM waitlist_entries w JOIN class_sessions s ON s.id = w.session_id "
        "JOIN class_types ct ON ct.id = s.class_type_id LEFT JOIN users u ON u.id = s.coach_id "
        "WHERE w.client_id = :c AND w.status IN ('waiting', 'offered') AND s.starts_at > :now "
        "ORDER BY s.starts_at",
        {"c": client_id, "now": now},
    )
