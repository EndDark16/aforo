"""Waitlist use cases (spec 9.3): join, leave, offers, accept/decline and the expiry sweep."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.exc import IntegrityError

from app.core.clock import Clock
from app.core.db import Database, UnitOfWork, constraint_name
from app.core.errors import AppError, not_found
from app.core.security import Principal
from app.modules.audit import service as audit
from app.modules.bookings import service as bookings
from app.modules.bookings.domain import ensure_bookable, ensure_client_not_blocked
from app.modules.bookings.schemas import BookingOut
from app.modules.catalog import service as catalog
from app.modules.catalog.service import SessionRow
from app.modules.credits import service as credits
from app.modules.studios import service as studios
from app.modules.studios.domain import StudioPolicies
from app.modules.waitlist import repository
from app.modules.waitlist.domain import (
    WaitlistStatus,
    ensure_transition,
    has_useful_time,
    offer_expires_at,
)
from app.modules.waitlist.schemas import MyWaitlistOut, WaitlistEntryOut


def _entry_out(row: Any, queue_position: int | None = None) -> WaitlistEntryOut:
    return WaitlistEntryOut(
        id=row.id,
        session_id=row.session_id,
        status=row.status,
        position=row.position,
        queue_position=queue_position,
        offer_expires_at=row.offer_expires_at,
    )


# ---------------------------------------------------------------- in-transaction helpers


async def active_entry(uow: UnitOfWork, session_id: uuid.UUID, client_id: uuid.UUID) -> Any:
    return await repository.active_for(uow, session_id, client_id)


async def active_count(uow: UnitOfWork, session_id: uuid.UUID) -> int:
    return len(await repository.for_session(uow, session_id))


async def flags_for_client(uow: UnitOfWork, client_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, Any]:
    return await repository.flags_for_client(uow, client_id, ids)


async def counts_for_sessions(uow: UnitOfWork, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    return await repository.counts_for_sessions(uow, ids)


async def roster_entries(uow: UnitOfWork, session_id: uuid.UUID) -> list[dict[str, Any]]:
    return [dict(r._mapping) for r in await repository.for_session(uow, session_id)]


async def _offer(uow: UnitOfWork, entry: Any, session: SessionRow, now: datetime, policies: StudioPolicies) -> None:
    expires = offer_expires_at(session.starts_at, now, policies)
    ensure_transition(WaitlistStatus(entry.status), WaitlistStatus.OFFERED)
    await repository.set_status(uow, entry.id, WaitlistStatus.OFFERED.value, expires)
    await uow.emit(
        "waitlist.offered",
        {
            "client_id": str(entry.client_id),
            "entry_id": str(entry.id),
            "session_id": str(session.id),
            "offer_expires_at": expires.isoformat(),
        },
    )


async def on_seat_released(uow: UnitOfWork, session: SessionRow, now: datetime, policies: StudioPolicies) -> bool:
    """Rule 8: a freed seat goes to the first waiting person in the same transaction.

    Returns True when an offer was made; the caller then keeps ``booked_count`` unchanged
    (the seat stays reserved for the offer). The session row must already be locked.
    """
    if session.status != "scheduled" or not has_useful_time(session.starts_at, now, policies):
        return False
    entry = await repository.first_waiting(uow, session.id)
    if entry is None:
        return False
    await _offer(uow, entry, session, now, policies)
    return True


async def offer_new_seat(uow: UnitOfWork, session: SessionRow, now: datetime, policies: StudioPolicies) -> bool:
    """A brand-new free seat (capacity increase): reserve it and offer it if someone waits."""
    if session.status != "scheduled" or not has_useful_time(session.starts_at, now, policies):
        return False
    entry = await repository.first_waiting(uow, session.id)
    if entry is None:
        return False
    if await catalog.take_seat(uow, session.id) is None:
        return False
    await _offer(uow, entry, session, now, policies)
    return True


async def expire_all_for_session(uow: UnitOfWork, session_id: uuid.UUID, *, notify: bool) -> int:
    """Expire every active entry (studio cancellation or class closing)."""
    entries = await repository.lock_active_for_session(uow, session_id)
    for e in entries:
        await repository.set_status(uow, e.id, WaitlistStatus.EXPIRED.value, e.offer_expires_at)
        if notify:
            await uow.emit(
                "waitlist.closed", {"client_id": str(e.client_id), "entry_id": str(e.id), "session_id": str(session_id)}
            )
    return len(entries)


async def expire_offers_for_closing(uow: UnitOfWork, session_id: uuid.UUID) -> int:
    """Rule 13: live offers of a closing class expire; their reserved seats are released."""
    entries = await repository.lock_active_for_session(uow, session_id)
    offered = 0
    for e in entries:
        if e.status == WaitlistStatus.OFFERED:
            offered += 1
            await catalog.release_seat(uow, session_id)
        await repository.set_status(uow, e.id, WaitlistStatus.EXPIRED.value, e.offer_expires_at)
    return offered


async def client_entries(uow: UnitOfWork, client_id: uuid.UUID, now: datetime) -> list[MyWaitlistOut]:
    rows = await repository.for_client(uow, client_id, now)
    return [MyWaitlistOut.model_validate({**dict(r._mapping), "queue_position": int(r.queue_position)}) for r in rows]


# ---------------------------------------------------------------- use cases


async def join(db: Database, principal: Principal, session_id: uuid.UUID, clock: Clock) -> WaitlistEntryOut:
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        member = await studios.get_membership(uow, principal.user_id)
        if member is None or member.role != "client" or not member.active:
            raise not_found("Client")
        ensure_client_not_blocked(member.blocked_until, now)
        session = await catalog.lock_session(uow, session_id)
        ensure_bookable(status=session.status, starts_at=session.starts_at, now=now, policies=ctx.policies)
        if await bookings.has_active_booking(uow, session_id, principal.user_id):
            raise AppError("ALREADY_BOOKED", "You already have a booking for this class")
        if await repository.active_for(uow, session_id, principal.user_id) is not None:
            raise AppError("ALREADY_ON_WAITLIST", "You are already on the waitlist")
        if session.booked_count < session.capacity:
            raise AppError(
                "WAITLIST_NOT_ALLOWED",
                "There are free spots: book directly",
                extra={"spots_left": session.capacity - session.booked_count},
            )
        position = await repository.next_position(uow, session_id)
        try:
            async with uow.conn.begin_nested():
                row = await repository.insert(
                    uow, session_id=session_id, client_id=principal.user_id, position=position, now=now
                )
        except IntegrityError as exc:
            if constraint_name(exc) == "uq_waitlist_active":
                raise AppError("ALREADY_ON_WAITLIST", "You are already on the waitlist") from exc
            raise
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="waitlist.joined",
            entity="waitlist_entry",
            entity_id=row.id,
            after={"session_id": session_id, "position": position},
        )
        queue = (await repository.flags_for_client(uow, principal.user_id, [session_id]))[session_id].queue_position
        return _entry_out(row, int(queue))


async def _leave_entry(
    uow: UnitOfWork,
    principal: Principal,
    session: SessionRow,
    entry: Any,
    now: datetime,
    policies: StudioPolicies,
    action: str,
) -> WaitlistEntryOut:
    ensure_transition(WaitlistStatus(entry.status), WaitlistStatus.LEFT)
    await repository.set_status(uow, entry.id, WaitlistStatus.LEFT.value, entry.offer_expires_at)
    # Declining an offer frees the reserved seat: offer it to the next person or release it.
    if entry.status == WaitlistStatus.OFFERED and not await on_seat_released(uow, session, now, policies):
        await catalog.release_seat(uow, session.id)
    await audit.record(
        uow,
        actor_id=principal.user_id,
        action=action,
        entity="waitlist_entry",
        entity_id=entry.id,
        before={"status": entry.status},
        after={"status": "left"},
    )
    updated = await repository.get(uow, entry.id)
    return _entry_out(updated)


async def leave(db: Database, principal: Principal, session_id: uuid.UUID, clock: Clock) -> WaitlistEntryOut:
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        session = await catalog.lock_session(uow, session_id)
        entry = await repository.active_for(uow, session_id, principal.user_id, lock=True)
        if entry is None:
            raise not_found("Waitlist entry")
        return await _leave_entry(uow, principal, session, entry, now, ctx.policies, "waitlist.left")


async def decline(db: Database, principal: Principal, entry_id: uuid.UUID, clock: Clock) -> WaitlistEntryOut:
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        peek = await repository.get(uow, entry_id)
        if peek is None or peek.client_id != principal.user_id:
            raise not_found("Waitlist entry")
        session = await catalog.lock_session(uow, peek.session_id)
        entry = await repository.lock(uow, entry_id)
        if entry is None:  # pragma: no cover
            raise not_found("Waitlist entry")
        if entry.status not in (WaitlistStatus.WAITING, WaitlistStatus.OFFERED):
            raise AppError("INVALID_STATE_TRANSITION", "This waitlist entry is no longer active")
        return await _leave_entry(uow, principal, session, entry, now, ctx.policies, "waitlist.declined")


async def accept_in_uow(uow: UnitOfWork, principal: Principal, entry_id: uuid.UUID, now: datetime) -> BookingOut:
    ctx = await studios.current(uow)
    peek = await repository.get(uow, entry_id)
    if peek is None or peek.client_id != principal.user_id:
        raise not_found("Waitlist entry")
    session = await catalog.lock_session(uow, peek.session_id)
    entry = await repository.lock(uow, entry_id)
    if entry is None:  # pragma: no cover
        raise not_found("Waitlist entry")
    if entry.status == WaitlistStatus.EXPIRED or (
        entry.status == WaitlistStatus.OFFERED and entry.offer_expires_at <= now
    ):
        raise AppError("OFFER_EXPIRED", "This offer has expired")
    if entry.status != WaitlistStatus.OFFERED:
        raise AppError("INVALID_STATE_TRANSITION", "There is no open offer for this entry")
    member = await studios.get_membership(uow, principal.user_id)
    if member is None or not member.active:
        raise not_found("Client")
    ensure_client_not_blocked(member.blocked_until, now)
    ensure_bookable(status=session.status, starts_at=session.starts_at, now=now, policies=ctx.policies)
    # The seat is already counted in booked_count; only the credit is taken here.
    lot_id = await credits.consume_for_booking(uow, principal.user_id, now)
    ensure_transition(WaitlistStatus.OFFERED, WaitlistStatus.ACCEPTED)
    await repository.set_status(uow, entry_id, WaitlistStatus.ACCEPTED.value, entry.offer_expires_at)
    out = await bookings.create_confirmed(
        uow,
        session_id=session.id,
        client_id=principal.user_id,
        lot_id=lot_id,
        source="waitlist",
        actor_id=principal.user_id,
        now=now,
    )
    out.credits_available = await credits.live_balance(uow, principal.user_id, now)
    return out


async def my_entries(db: Database, principal: Principal, clock: Clock) -> list[MyWaitlistOut]:
    async with db.tenant(principal.studio_id) as uow:
        return await client_entries(uow, principal.user_id, clock.now())


async def expire_offers_for_studio(db: Database, studio_id: uuid.UUID, now: datetime, limit: int = 200) -> int:
    """Sweep: one transaction per session; expired offers pass to the next person (rule 8)."""
    async with db.tenant(studio_id) as uow:
        session_ids = await repository.sessions_with_expired_offers(uow, now, limit)
    processed = 0
    for session_id in session_ids:
        async with db.tenant(studio_id) as uow:
            ctx = await studios.current(uow)
            session = await catalog.lock_session(uow, session_id)
            for entry in await repository.lock_expired_offers(uow, session_id, now):
                ensure_transition(WaitlistStatus.OFFERED, WaitlistStatus.EXPIRED)
                await repository.set_status(uow, entry.id, WaitlistStatus.EXPIRED.value, entry.offer_expires_at)
                await uow.emit(
                    "waitlist.expired",
                    {"client_id": str(entry.client_id), "entry_id": str(entry.id), "session_id": str(session_id)},
                )
                if not await on_seat_released(uow, session, now, ctx.policies):
                    await catalog.release_seat(uow, session_id)
                processed += 1
    return processed
