"""Attendance (spec 9.5): marking, no-show blocking and the automatic close sweep (rule 13)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from app.core.clock import Clock
from app.core.db import Database, UnitOfWork
from app.core.errors import AppError, not_found
from app.core.security import Principal
from app.modules.attendance.domain import (
    AttendanceMark,
    block_until_after_no_show,
    no_show_window_start,
    unmarked_outcome,
)
from app.modules.attendance.schemas import AttendanceOut
from app.modules.audit import service as audit
from app.modules.bookings import service as bookings
from app.modules.bookings.domain import BookingStatus, ensure_transition
from app.modules.catalog import service as catalog
from app.modules.credits import service as credits
from app.modules.studios import service as studios
from app.modules.studios.domain import StudioPolicies
from app.modules.waitlist import service as waitlist

# Attendance can be taken from shortly before the class starts.
MARK_OPENS_BEFORE = timedelta(hours=1)


async def apply_no_show(
    uow: UnitOfWork, booking: Any, *, now: datetime, policies: StudioPolicies, actor_id: uuid.UUID | None
) -> datetime | None:
    """Rule 7: write the informational ledger row and block the client if the limit is hit."""
    await credits.record(
        uow,
        client_id=booking.client_id,
        lot_id=booking.lot_id,
        delta=0,
        reason="no_show",
        now=now,
        booking_id=booking.id,
        actor_id=actor_id,
    )
    count = await bookings.count_no_shows_since(uow, booking.client_id, no_show_window_start(now, policies))
    until = block_until_after_no_show(no_shows_in_window=count, now=now, policies=policies)
    if until is None:
        return None
    member = await studios.lock_membership(uow, booking.client_id)
    if member is not None and (member.blocked_until is None or member.blocked_until < until):
        await studios.set_blocked_until(uow, booking.client_id, until)
        await uow.emit(
            "client.blocked",
            {"client_id": str(booking.client_id), "blocked_until": until.isoformat(), "no_shows": count},
        )
        return until
    return None


async def mark(
    db: Database, principal: Principal, session_id: uuid.UUID, marks: dict[uuid.UUID, AttendanceMark], clock: Clock
) -> AttendanceOut:
    if not marks:
        raise AppError("VALIDATION_ERROR", "Send at least one booking")
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        session = await catalog.lock_session(uow, session_id)
        if session.status != "scheduled":
            raise AppError("INVALID_STATE_TRANSITION", "Attendance can only be taken on open classes")
        if now < session.starts_at - MARK_OPENS_BEFORE:
            raise AppError("INVALID_STATE_TRANSITION", "Attendance opens one hour before the class")
        blocked: list[uuid.UUID] = []
        for booking_id, value in sorted(marks.items(), key=lambda kv: str(kv[0])):
            booking = await bookings.lock_booking(uow, booking_id)
            if booking is None or booking.session_id != session_id:
                raise not_found("Booking")
            current = BookingStatus(booking.status)
            target = BookingStatus(value)
            if current == target:
                continue
            ensure_transition(current, target)
            await bookings.set_status(uow, booking_id, target)
            if target is BookingStatus.NO_SHOW and await apply_no_show(
                uow, booking, now=now, policies=ctx.policies, actor_id=principal.user_id
            ):
                blocked.append(booking.client_id)
            await audit.record(
                uow,
                actor_id=principal.user_id,
                action="attendance.marked",
                entity="booking",
                entity_id=booking_id,
                before={"status": current.value},
                after={"status": target.value},
            )
        await catalog.update_session(uow, session_id, {"attendance_taken": True})
        return AttendanceOut(session_id=session_id, marked=len(marks), clients_blocked=blocked)


async def close_due_sessions(db: Database, studio_id: uuid.UUID, now: datetime, limit: int = 200) -> int:
    """Rule 13 sweep for one studio (sessions locked with SKIP LOCKED, safe in parallel)."""
    async with db.tenant(studio_id) as uow:
        ctx = await studios.current(uow)
        sessions = await catalog.sessions_due_for_close(uow, now, ctx.policies.session_close_after_minutes, limit)
        for session in sessions:
            outcome = BookingStatus(unmarked_outcome(session.attendance_taken))
            for b in await bookings.lock_for_session(uow, session.id, (BookingStatus.CONFIRMED.value,)):
                await bookings.set_status(uow, b.id, outcome)
                if outcome is BookingStatus.NO_SHOW:
                    await apply_no_show(uow, b, now=now, policies=ctx.policies, actor_id=None)
            await waitlist.expire_offers_for_closing(uow, session.id)
            await catalog.update_session(uow, session.id, {"status": "completed"})
        return len(sessions)
