from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from app.core.db import UnitOfWork

_COLS = "id, session_id, client_id, lot_id, status, source, cancelled_at, created_at"


async def insert(
    uow: UnitOfWork, *, session_id: uuid.UUID, client_id: uuid.UUID, lot_id: uuid.UUID, source: str, now: datetime
) -> Row[Any]:
    return await uow.one(
        "INSERT INTO bookings (studio_id, session_id, client_id, lot_id, source, created_at) "
        f"VALUES (:sid, :session, :client, :lot, :source, :now) RETURNING {_COLS}",
        {"sid": uow.studio_id, "session": session_id, "client": client_id, "lot": lot_id, "source": source, "now": now},
    )


async def get(uow: UnitOfWork, booking_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_COLS} FROM bookings WHERE id = :id", {"id": booking_id})


async def lock(uow: UnitOfWork, booking_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_COLS} FROM bookings WHERE id = :id FOR UPDATE", {"id": booking_id})


async def active_for(uow: UnitOfWork, session_id: uuid.UUID, client_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(
        f"SELECT {_COLS} FROM bookings WHERE session_id = :s AND client_id = :c AND status = 'confirmed'",
        {"s": session_id, "c": client_id},
    )


async def set_status(uow: UnitOfWork, booking_id: uuid.UUID, status: str, cancelled_at: datetime | None = None) -> None:
    await uow.execute(
        "UPDATE bookings SET status = :status, cancelled_at = coalesce(:at, cancelled_at) WHERE id = :id",
        {"status": status, "at": cancelled_at, "id": booking_id},
    )


async def lock_for_session(uow: UnitOfWork, session_id: uuid.UUID, statuses: tuple[str, ...]) -> list[Row[Any]]:
    return await uow.all(
        f"SELECT {_COLS} FROM bookings WHERE session_id = :s AND status = ANY(CAST(:st AS booking_status[])) "
        "ORDER BY created_at FOR UPDATE",
        {"s": session_id, "st": list(statuses)},
    )


async def roster(uow: UnitOfWork, session_id: uuid.UUID) -> list[Row[Any]]:
    return await uow.all(
        "SELECT b.id, b.client_id, b.status, b.source, b.created_at, b.cancelled_at, "
        "u.full_name AS client_name, u.phone AS client_phone "
        "FROM bookings b JOIN users u ON u.id = b.client_id "
        "WHERE b.session_id = :s ORDER BY (b.status IN ('confirmed','attended','no_show')) DESC, u.full_name",
        {"s": session_id},
    )


_CLIENT_BOOKING = (
    "SELECT b.id, b.session_id, b.client_id, b.status, b.source, b.cancelled_at, b.created_at, "
    "s.starts_at, s.ends_at, s.status AS session_status, ct.name AS class_name, ct.color, "
    "u.full_name AS coach_name "
    "FROM bookings b JOIN class_sessions s ON s.id = b.session_id "
    "JOIN class_types ct ON ct.id = s.class_type_id LEFT JOIN users u ON u.id = s.coach_id "
)
# Still to come: a confirmed seat in a class that has not ended. Everything else is history.
_AHEAD = "(b.status = 'confirmed' AND s.ends_at >= :now)"


async def for_client(
    uow: UnitOfWork,
    client_id: uuid.UUID,
    *,
    upcoming: bool,
    now: datetime,
    limit: int,
    after: tuple[datetime, uuid.UUID] | None = None,
) -> list[Row[Any]]:
    """Upcoming bookings soonest first, or the history most recent class first (keyset pages)."""
    params: dict[str, Any] = {"c": client_id, "now": now, "limit": limit}
    if upcoming:
        return await uow.all(
            _CLIENT_BOOKING + f"WHERE b.client_id = :c AND {_AHEAD} ORDER BY s.starts_at, b.id LIMIT :limit",
            params,
        )
    keyset = ""
    if after is not None:
        keyset = "AND (s.starts_at, b.id) < (:at, :bid) "
        params.update(at=after[0], bid=after[1])
    return await uow.all(
        _CLIENT_BOOKING + f"WHERE b.client_id = :c AND NOT {_AHEAD} {keyset}"
        "ORDER BY s.starts_at DESC, b.id DESC LIMIT :limit",
        params,
    )


async def flags_for_client(
    uow: UnitOfWork, client_id: uuid.UUID, session_ids: list[uuid.UUID]
) -> dict[uuid.UUID, Row[Any]]:
    if not session_ids:
        return {}
    rows = await uow.all(
        "SELECT DISTINCT ON (session_id) session_id, id, status FROM bookings "
        "WHERE client_id = :c AND session_id = ANY(:ids) "
        "ORDER BY session_id, (status = 'confirmed') DESC, created_at DESC",
        {"c": client_id, "ids": session_ids},
    )
    return {r.session_id: r for r in rows}


async def count_no_shows_since(uow: UnitOfWork, client_id: uuid.UUID, since: datetime) -> int:
    value = await uow.scalar(
        "SELECT count(*) FROM bookings b JOIN class_sessions s ON s.id = b.session_id "
        "WHERE b.client_id = :c AND b.status = 'no_show' AND s.starts_at >= :since",
        {"c": client_id, "since": since},
    )
    return int(value)
