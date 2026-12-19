"""Booking use cases (spec 9.1, 9.2) and session management by the studio.

Lock order everywhere: class_sessions row -> credit_lots -> waitlist_entries.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.exc import IntegrityError

from app.core.clock import Clock
from app.core.db import Database, UnitOfWork, constraint_name
from app.core.errors import AppError, not_found
from app.core.pagination import Page, clamp_limit, decode_cursor, encode_cursor
from app.core.security import Principal
from app.modules.audit import service as audit
from app.modules.bookings import repository
from app.modules.bookings.domain import (
    BookingStatus,
    booking_window,
    cancellation_status,
    ensure_bookable,
    ensure_client_not_blocked,
    ensure_transition,
)
from app.modules.bookings.schemas import (
    BookingOut,
    CancelOut,
    MyBookingOut,
    MyBookingsOut,
    RosterBookingOut,
    RosterOut,
    RosterWaitlistOut,
    SessionCancelOut,
    SessionPatch,
)
from app.modules.catalog import service as catalog
from app.modules.catalog.schemas import SessionOut
from app.modules.credits import service as credits
from app.modules.studios import service as studios
from app.modules.waitlist import service as waitlist

MAX_CALENDAR_RANGE = timedelta(days=62)


def _booking_out(row: Any) -> BookingOut:
    return BookingOut(
        id=row.id,
        session_id=row.session_id,
        client_id=row.client_id,
        status=row.status,
        source=row.source,
        created_at=row.created_at,
        cancelled_at=row.cancelled_at,
    )


# ---------------------------------------------------------------- in-transaction helpers


async def create_confirmed(
    uow: UnitOfWork,
    *,
    session_id: uuid.UUID,
    client_id: uuid.UUID,
    lot_id: uuid.UUID,
    source: str,
    actor_id: uuid.UUID,
    now: datetime,
) -> BookingOut:
    """Insert the booking, its ``-1 booking`` ledger row, audit and outbox event."""
    try:
        async with uow.conn.begin_nested():
            row = await repository.insert(
                uow, session_id=session_id, client_id=client_id, lot_id=lot_id, source=source, now=now
            )
    except IntegrityError as exc:
        if constraint_name(exc) == "uq_bookings_active":
            raise AppError("ALREADY_BOOKED", "You already have a booking for this class") from exc
        raise
    await credits.record(
        uow,
        client_id=client_id,
        lot_id=lot_id,
        delta=-1,
        reason="booking",
        now=now,
        booking_id=row.id,
        actor_id=actor_id,
    )
    await audit.record(
        uow,
        actor_id=actor_id,
        action="booking.confirmed",
        entity="booking",
        entity_id=row.id,
        after={"session_id": session_id, "client_id": client_id, "source": source},
    )
    await uow.emit(
        "booking.confirmed",
        {"client_id": str(client_id), "booking_id": str(row.id), "session_id": str(session_id), "source": source},
    )
    return _booking_out(row)


async def has_active_booking(uow: UnitOfWork, session_id: uuid.UUID, client_id: uuid.UUID) -> bool:
    return await repository.active_for(uow, session_id, client_id) is not None


async def lock_for_session(uow: UnitOfWork, session_id: uuid.UUID, statuses: tuple[str, ...]) -> list[Any]:
    return await repository.lock_for_session(uow, session_id, statuses)


async def lock_booking(uow: UnitOfWork, booking_id: uuid.UUID) -> Any:
    return await repository.lock(uow, booking_id)


async def set_status(uow: UnitOfWork, booking_id: uuid.UUID, status: BookingStatus, at: datetime | None = None) -> None:
    await repository.set_status(uow, booking_id, status.value, at)


async def count_no_shows_since(uow: UnitOfWork, client_id: uuid.UUID, since: datetime) -> int:
    return await repository.count_no_shows_since(uow, client_id, since)


HISTORY_PAGE = 20


async def _my_booking_mapper(uow: UnitOfWork) -> Callable[[Any], MyBookingOut]:
    ctx = await studios.current(uow)
    cutoff = timedelta(hours=ctx.policies.cancel_cutoff_hours)

    def to_out(r: Any) -> MyBookingOut:
        data = dict(r._mapping)
        data["late_cancel_from"] = r.starts_at - cutoff
        return MyBookingOut.model_validate(data)

    return to_out


async def client_history(
    uow: UnitOfWork, client_id: uuid.UUID, now: datetime, *, cursor: str | None, limit: int | None
) -> Page[MyBookingOut]:
    size = clamp_limit(limit) if limit is not None else HISTORY_PAGE
    to_out = await _my_booking_mapper(uow)
    rows = await repository.for_client(
        uow, client_id, upcoming=False, now=now, limit=size + 1, after=decode_cursor(cursor)
    )
    nxt = encode_cursor(rows[size - 1].starts_at, rows[size - 1].id) if len(rows) > size else None
    return Page[MyBookingOut](items=[to_out(r) for r in rows[:size]], next_cursor=nxt)


async def client_bookings(uow: UnitOfWork, client_id: uuid.UUID, now: datetime, limit: int = 50) -> MyBookingsOut:
    to_out = await _my_booking_mapper(uow)
    upcoming = [to_out(r) for r in await repository.for_client(uow, client_id, upcoming=True, now=now, limit=limit)]
    history = await client_history(uow, client_id, now, cursor=None, limit=None)
    return MyBookingsOut(upcoming=upcoming, past=history.items, past_next_cursor=history.next_cursor)


async def my_history(
    db: Database, principal: Principal, clock: Clock, *, cursor: str | None, limit: int | None
) -> Page[MyBookingOut]:
    async with db.tenant(principal.studio_id) as uow:
        return await client_history(uow, principal.user_id, clock.now(), cursor=cursor, limit=limit)


async def staff_client_history(
    db: Database, principal: Principal, client_id: uuid.UUID, clock: Clock, *, cursor: str | None, limit: int | None
) -> Page[MyBookingOut]:
    async with db.tenant(principal.studio_id) as uow:
        member = await studios.get_membership(uow, client_id)
        if member is None or member.role != "client":
            raise not_found("Client")
        return await client_history(uow, client_id, clock.now(), cursor=cursor, limit=limit)


# ---------------------------------------------------------------- 9.1 book


async def book_in_uow(uow: UnitOfWork, principal: Principal, session_id: uuid.UUID, now: datetime) -> BookingOut:
    ctx = await studios.current(uow)
    member = await studios.get_membership(uow, principal.user_id)
    if member is None or member.role != "client" or not member.active:
        raise not_found("Client")
    ensure_client_not_blocked(member.blocked_until, now)
    session = await catalog.get_session_out(uow, session_id)
    ensure_bookable(status=session.status, starts_at=session.starts_at, now=now, policies=ctx.policies)
    if await repository.active_for(uow, session_id, principal.user_id) is not None:
        raise AppError("ALREADY_BOOKED", "You already have a booking for this class")
    if await waitlist.active_entry(uow, session_id, principal.user_id) is not None:
        raise AppError("ALREADY_ON_WAITLIST", "You are on the waitlist for this class")
    # Rule 1: the conditional UPDATE is the only thing that hands out seats.
    if await catalog.take_seat(uow, session_id) is None:
        raise AppError("SESSION_FULL", "This class is full", extra={"waitlist_available": True})
    # Rule 3/4: conditional decrement of the lot that expires first. Raising here rolls back
    # the savepoint opened by the idempotency wrapper, which also gives the seat back.
    lot_id = await credits.consume_for_booking(uow, principal.user_id, now)
    out = await create_confirmed(
        uow,
        session_id=session_id,
        client_id=principal.user_id,
        lot_id=lot_id,
        source="direct",
        actor_id=principal.user_id,
        now=now,
    )
    out.credits_available = await credits.live_balance(uow, principal.user_id, now)
    return out


# ---------------------------------------------------------------- 9.2 cancel


async def cancel(db: Database, principal: Principal, booking_id: uuid.UUID, clock: Clock) -> CancelOut:
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        peek = await repository.get(uow, booking_id)
        if peek is None or (principal.role == "client" and peek.client_id != principal.user_id):
            raise not_found("Booking")
        session = await catalog.lock_session(uow, peek.session_id)
        booking = await repository.lock(uow, booking_id)
        if booking is None:  # pragma: no cover - rows are never deleted
            raise not_found("Booking")
        if booking.status != BookingStatus.CONFIRMED:
            raise AppError("INVALID_STATE_TRANSITION", "Only confirmed bookings can be cancelled")
        if session.status != "scheduled" or now >= session.starts_at:
            raise AppError("INVALID_STATE_TRANSITION", "The class already started or is closed")
        target = cancellation_status(session.starts_at, now, ctx.policies)
        ensure_transition(BookingStatus.CONFIRMED, target)
        await repository.set_status(uow, booking_id, target.value, now)
        refunded = False
        if target is BookingStatus.CANCELLED:
            refunded = await credits.refund_on_cancel(
                uow,
                client_id=booking.client_id,
                lot_id=booking.lot_id,
                booking_id=booking_id,
                actor_id=principal.user_id,
                now=now,
            )
        offered = await waitlist.on_seat_released(uow, session, now, ctx.policies)
        if not offered:
            await catalog.release_seat(uow, session.id)
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="booking.cancelled",
            entity="booking",
            entity_id=booking_id,
            before={"status": "confirmed"},
            after={"status": target.value, "credit_refunded": refunded},
        )
        await uow.emit(
            "booking.cancelled",
            {
                "client_id": str(booking.client_id),
                "booking_id": str(booking_id),
                "session_id": str(session.id),
                "late": target is BookingStatus.CANCELLED_LATE,
                "credit_refunded": refunded,
                "by_staff": principal.role != "client",
            },
        )
        updated = await repository.get(uow, booking_id)
        return CancelOut(
            booking=_booking_out(updated),
            late=target is BookingStatus.CANCELLED_LATE,
            credit_refunded=refunded,
            seat_offered_to_waitlist=offered,
        )


async def my_bookings(db: Database, principal: Principal, clock: Clock) -> MyBookingsOut:
    async with db.tenant(principal.studio_id) as uow:
        return await client_bookings(uow, principal.user_id, clock.now())


# ---------------------------------------------------------------- calendar and sessions


async def calendar(
    db: Database, principal: Principal, *, start: datetime, end: datetime, clock: Clock
) -> list[SessionOut]:
    if end <= start:
        raise AppError("VALIDATION_ERROR", "'to' must be after 'from'")
    if end - start > MAX_CALENDAR_RANGE:
        raise AppError("VALIDATION_ERROR", "The range cannot exceed 62 days")
    async with db.tenant(principal.studio_id) as uow:
        sessions = await catalog.list_session_outs(uow, start=start, end=end)
        await _decorate(uow, principal, sessions, clock.now())
        return sessions


async def get_session(db: Database, principal: Principal, session_id: uuid.UUID, clock: Clock) -> SessionOut:
    async with db.tenant(principal.studio_id) as uow:
        s = await catalog.get_session_out(uow, session_id)
        await _decorate(uow, principal, [s], clock.now())
        return s


async def _decorate(uow: UnitOfWork, principal: Principal, sessions: list[SessionOut], now: datetime) -> None:
    """Add the booking window and the caller's own booking/waitlist state (clients) or queue sizes (staff)."""
    policies = (await studios.current(uow)).policies
    for s in sessions:
        s.booking_opens_at, s.booking_closes_at = booking_window(s.starts_at, policies)
    ids = [s.id for s in sessions]
    if principal.role != "client":
        counts = await waitlist.counts_for_sessions(uow, ids)
        for s in sessions:
            s.waitlist_count = counts.get(s.id, 0)
        return
    bflags = await repository.flags_for_client(uow, principal.user_id, ids)
    wflags = await waitlist.flags_for_client(uow, principal.user_id, ids)
    for s in sessions:
        if (b := bflags.get(s.id)) is not None:
            s.my_booking_id, s.my_booking_status = b.id, b.status
        if (w := wflags.get(s.id)) is not None:
            s.my_waitlist_id, s.my_waitlist_status = w.id, w.status
            s.my_waitlist_position = int(w.queue_position) if w.status == "waiting" else None
            live_offer = w.status == "offered" and w.offer_expires_at is not None and w.offer_expires_at > now
            s.my_offer_expires_at = w.offer_expires_at if live_offer else None


async def roster(db: Database, principal: Principal, session_id: uuid.UUID) -> RosterOut:
    async with db.tenant(principal.studio_id) as uow:
        await catalog.get_session_out(uow, session_id)
        bookings = [RosterBookingOut.model_validate(r._mapping) for r in await repository.roster(uow, session_id)]
        entries = [RosterWaitlistOut.model_validate(e) for e in await waitlist.roster_entries(uow, session_id)]
        return RosterOut(bookings=bookings, waitlist=entries)


async def update_session(
    db: Database, principal: Principal, session_id: uuid.UUID, data: SessionPatch, clock: Clock
) -> SessionOut:
    now = clock.now()
    fields = data.model_dump(exclude_unset=True)
    if "capacity" in fields and fields["capacity"] is None:
        raise AppError("VALIDATION_ERROR", "capacity cannot be null")
    if "starts_at" in fields and fields["starts_at"] is None:
        raise AppError("VALIDATION_ERROR", "starts_at cannot be null")
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        session = await catalog.lock_session(uow, session_id)
        if session.status != "scheduled":
            raise AppError("INVALID_STATE_TRANSITION", "Only scheduled sessions can be edited")
        changes: dict[str, Any] = {}
        if "capacity" in fields:
            if fields["capacity"] < session.booked_count:
                raise AppError(
                    "CONFLICT",
                    "Capacity cannot be lower than the seats already taken",
                    extra={"booked_count": session.booked_count},
                )
            changes["capacity"] = fields["capacity"]
        if "coach_id" in fields:
            if fields["coach_id"] is not None:
                await studios.require_staff(uow, fields["coach_id"])
            changes["coach_id"] = fields["coach_id"]
        if "starts_at" in fields:
            starts_at: datetime = fields["starts_at"]
            if starts_at.tzinfo is None:
                raise AppError("VALIDATION_ERROR", "starts_at must include a timezone")
            if session.booked_count > 0 or await waitlist.active_count(uow, session_id) > 0:
                raise AppError("CONFLICT", "The time can only change while the class has no bookings")
            if starts_at <= now:
                raise AppError("VALIDATION_ERROR", "starts_at must be in the future")
            changes["starts_at"] = starts_at
            changes["ends_at"] = starts_at + (session.ends_at - session.starts_at)
        if changes:
            await catalog.update_session(uow, session_id, changes)
            await audit.record(
                uow,
                actor_id=principal.user_id,
                action="session.updated",
                entity="session",
                entity_id=session_id,
                before={k: getattr(session, k) for k in changes},
                after=changes,
            )
        if "capacity" in changes and changes["capacity"] > session.capacity:
            # New seats go to the waitlist first (rule 8).
            refreshed = await catalog.lock_session(uow, session_id)
            for _ in range(refreshed.capacity - refreshed.booked_count):
                if not await waitlist.offer_new_seat(uow, refreshed, now, ctx.policies):
                    break
        return await catalog.get_session_out(uow, session_id)


async def cancel_session(db: Database, principal: Principal, session_id: uuid.UUID, clock: Clock) -> SessionCancelOut:
    """Rule 14: everyone is refunded (expired lots revived until tomorrow) and notified."""
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        session = await catalog.lock_session(uow, session_id)
        if session.status != "scheduled":
            raise AppError("INVALID_STATE_TRANSITION", "Only scheduled sessions can be cancelled")
        bookings = await repository.lock_for_session(
            uow, session_id, (BookingStatus.CONFIRMED.value, BookingStatus.ATTENDED.value, BookingStatus.NO_SHOW.value)
        )
        for b in bookings:
            ensure_transition(BookingStatus(b.status), BookingStatus.CANCELLED_BY_STUDIO)
            await repository.set_status(uow, b.id, BookingStatus.CANCELLED_BY_STUDIO.value, now)
            await credits.refund_studio_cancel(
                uow,
                client_id=b.client_id,
                lot_id=b.lot_id,
                booking_id=b.id,
                actor_id=principal.user_id,
                now=now,
                timezone=ctx.timezone,
            )
            await uow.emit(
                "session.cancelled",
                {
                    "client_id": str(b.client_id),
                    "session_id": str(session_id),
                    "booking_id": str(b.id),
                    "refunded": True,
                },
            )
        expired = await waitlist.expire_all_for_session(uow, session_id, notify=True)
        await catalog.update_session(uow, session_id, {"status": "cancelled", "booked_count": 0})
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="session.cancelled",
            entity="session",
            entity_id=session_id,
            before={"status": "scheduled"},
            after={"status": "cancelled", "bookings_cancelled": len(bookings), "waitlist_expired": expired},
        )
        return SessionCancelOut(session_id=session_id, bookings_cancelled=len(bookings), waitlist_expired=expired)
