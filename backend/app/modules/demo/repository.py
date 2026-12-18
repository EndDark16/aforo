from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import text

from app.core.db import UnitOfWork

if TYPE_CHECKING:
    from app.modules.demo.service import _BulkHistory


async def purge_demo_studio(uow: UnitOfWork) -> int:
    """Calls the SECURITY DEFINER purge, which only ever touches the ``pulso-demo`` tenant."""
    value = await uow.scalar("SELECT app_purge_demo_studio()")
    return int(value)


async def mark_members_demo(uow: UnitOfWork) -> None:
    await uow.execute("UPDATE studio_members SET is_demo = true")


async def settle_pending_outbox(uow: UnitOfWork, at: datetime) -> int:
    """Historical seed events are marked processed so the demo inbox only shows fresh mail."""
    rows = await uow.all(
        "UPDATE outbox_events SET processed_at = :at WHERE processed_at IS NULL RETURNING id", {"at": at}
    )
    return len(rows)


async def demo_user_id(uow: UnitOfWork, email: str) -> uuid.UUID | None:
    row = await uow.first(
        "SELECT u.id FROM users u JOIN studio_members m ON m.user_id = u.id WHERE u.email = :email AND m.is_demo",
        {"email": email},
    )
    return None if row is None else row.id


async def set_joined_at(uow: UnitOfWork, joined: Sequence[tuple[uuid.UUID, datetime]]) -> None:
    """Members joined over the months, not on the day the seed ran."""
    rows = [{"uid": uid, "at": at} for uid, at in joined]
    await uow.conn.execute(text("UPDATE studio_members SET created_at = :at WHERE user_id = :uid"), rows)
    await uow.conn.execute(text("UPDATE users SET created_at = :at WHERE id = :uid"), rows)


async def set_blocked_until(uow: UnitOfWork, blocked: Sequence[tuple[uuid.UUID, datetime]]) -> None:
    if blocked:
        await uow.conn.execute(
            text("UPDATE studio_members SET blocked_until = :until WHERE user_id = :uid"),
            [{"uid": uid, "until": until} for uid, until in blocked],
        )


async def bulk_history(uow: UnitOfWork, history: _BulkHistory) -> None:
    """Write the simulated months: purchases, lots, bookings, ledger and closed sessions."""
    statements = (
        (
            "INSERT INTO purchases (id, studio_id, client_id, package_id, amount_cop, method, sold_by, created_at) "
            "VALUES (:id, :sid, :cid, :pkg, :amount, CAST(:method AS payment_method), :seller, :at)",
            history.purchases,
        ),
        (
            "INSERT INTO credit_lots (id, studio_id, client_id, purchase_id, granted, remaining, expires_at, "
            "created_at, updated_at) VALUES (:id, :sid, :cid, :pid, :granted, :remaining, :exp, :at, :at)",
            history.lots,
        ),
        (
            "INSERT INTO bookings (id, studio_id, session_id, client_id, lot_id, status, source, cancelled_at, "
            "created_at, updated_at) VALUES (:id, :sid, :session, :cid, :lot, CAST(:status AS booking_status), "
            "'direct', :cancelled, :at, :updated)",
            history.bookings,
        ),
        (
            "INSERT INTO credit_ledger (studio_id, client_id, lot_id, delta, reason, booking_id, actor_id, created_at) "
            "VALUES (:sid, :cid, :lot, :delta, CAST(:reason AS ledger_reason), :bid, :actor, :at)",
            history.ledger_rows,
        ),
        (
            "UPDATE class_sessions SET booked_count = :n, status = 'completed', attendance_taken = true WHERE id = :id",
            history.sessions,
        ),
    )
    for sql, rows in statements:
        if rows:
            await uow.conn.execute(text(sql), rows)
