"""Credit use cases: packages, purchases, lots and the immutable ledger."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from app.core.clock import Clock
from app.core.db import Database, UnitOfWork
from app.core.errors import AppError, not_found
from app.core.pagination import Page, clamp_limit, decode_cursor, encode_cursor
from app.core.security import Principal
from app.modules.audit import service as audit
from app.modules.credits import repository
from app.modules.credits.domain import LedgerReason, courtesy_expiry, is_lot_live, lot_expires_at
from app.modules.credits.schemas import (
    CreditsOut,
    LedgerEntryOut,
    LotOut,
    PackageIn,
    PackageOut,
    PackagePatch,
    PurchaseIn,
    PurchaseOut,
)
from app.modules.studios import service as studios

REMINDER_HORIZON = timedelta(days=3)


def _lot_out(row: Any, now: datetime) -> LotOut:
    return LotOut(
        id=row.id,
        granted=row.granted,
        remaining=row.remaining,
        expires_at=row.expires_at,
        created_at=row.created_at,
        expired=not is_lot_live(row.expires_at, now),
        package_name=getattr(row, "package_name", None),
        purchased_at=getattr(row, "purchased_at", None),
    )


# ---------------------------------------------------------------- in-transaction helpers


async def live_balance(uow: UnitOfWork, client_id: uuid.UUID, now: datetime) -> int:
    return await repository.live_balance(uow, client_id, now)


async def record(
    uow: UnitOfWork,
    *,
    client_id: uuid.UUID,
    lot_id: uuid.UUID,
    delta: int,
    reason: LedgerReason,
    now: datetime,
    booking_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    note: str | None = None,
) -> None:
    await repository.insert_ledger(
        uow,
        client_id=client_id,
        lot_id=lot_id,
        delta=delta,
        reason=reason,
        booking_id=booking_id,
        actor_id=actor_id,
        note=note,
        created_at=now,
    )


async def consume_for_booking(uow: UnitOfWork, client_id: uuid.UUID, now: datetime) -> uuid.UUID:
    """Take one credit (FIFO by expiry) or raise NO_CREDITS. The ledger row is written
    by the caller once the booking id is known."""
    lot_id = await repository.consume_one(uow, client_id, now)
    if lot_id is None:
        raise AppError("NO_CREDITS", "You have no active credits. Buy a package to book.")
    return lot_id


async def refund_on_cancel(
    uow: UnitOfWork,
    *,
    client_id: uuid.UUID,
    lot_id: uuid.UUID,
    booking_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    now: datetime,
) -> bool:
    """Rule 5: return the credit to its own lot only if that lot is still live."""
    lot = await repository.lock_lot(uow, lot_id)
    if lot is None:  # pragma: no cover - FK guarantees the lot exists
        raise not_found("Credit lot")
    if is_lot_live(lot.expires_at, now):
        await repository.add_to_lot(uow, lot_id, 1)
        await record(
            uow,
            client_id=client_id,
            lot_id=lot_id,
            delta=1,
            reason="refund",
            now=now,
            booking_id=booking_id,
            actor_id=actor_id,
        )
        return True
    await record(
        uow,
        client_id=client_id,
        lot_id=lot_id,
        delta=0,
        reason="refund_skipped_expired",
        now=now,
        booking_id=booking_id,
        actor_id=actor_id,
    )
    return False


async def refund_studio_cancel(
    uow: UnitOfWork,
    *,
    client_id: uuid.UUID,
    lot_id: uuid.UUID,
    booking_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    now: datetime,
    timezone: str,
) -> None:
    """Rule 14: always refund; an expired lot is revived until the end of the next local day."""
    lot = await repository.lock_lot(uow, lot_id)
    if lot is None:  # pragma: no cover
        raise not_found("Credit lot")
    new_expiry = None if is_lot_live(lot.expires_at, now) else courtesy_expiry(lot.expires_at, now, timezone)
    await repository.add_to_lot(uow, lot_id, 1, new_expiry)
    await record(
        uow,
        client_id=client_id,
        lot_id=lot_id,
        delta=1,
        reason="studio_cancel_refund",
        now=now,
        booking_id=booking_id,
        actor_id=actor_id,
    )


async def client_credits(uow: UnitOfWork, client_id: uuid.UUID, now: datetime) -> CreditsOut:
    lots = [_lot_out(r, now) for r in await repository.client_lots(uow, client_id)]
    return CreditsOut(available=sum(lot.remaining for lot in lots if not lot.expired), lots=lots)


async def ledger(
    uow: UnitOfWork, client_id: uuid.UUID, *, cursor: str | None, limit: int | None
) -> Page[LedgerEntryOut]:
    size = clamp_limit(limit)
    rows = await repository.ledger_page(uow, client_id, limit=size, after=decode_cursor(cursor))
    items = [LedgerEntryOut.model_validate(r._mapping) for r in rows[:size]]
    nxt = encode_cursor(rows[size - 1].created_at, rows[size - 1].id) if len(rows) > size else None
    return Page[LedgerEntryOut](items=items, next_cursor=nxt)


async def expire_due_lots(uow: UnitOfWork, now: datetime, limit: int = 500) -> int:
    """Rule 10 sweep for the current studio: write ``expire`` with -remaining and zero the lot."""
    rows = await repository.expired_lots_batch(uow, now, limit)
    for lot in rows:
        await record(uow, client_id=lot.client_id, lot_id=lot.id, delta=-lot.remaining, reason="expire", now=now)
        await repository.zero_lot(uow, lot.id)
        await uow.emit(
            "credits.expired",
            {
                "client_id": str(lot.client_id),
                "lot_id": str(lot.id),
                "credits": lot.remaining,
                "expires_at": lot.expires_at.isoformat(),
            },
        )
    return len(rows)


async def send_expiry_reminders(uow: UnitOfWork, now: datetime, limit: int = 500) -> int:
    rows = await repository.lots_needing_reminder(uow, now, now + REMINDER_HORIZON, limit)
    for lot in rows:
        await repository.mark_reminded(uow, lot.id, now)
        await uow.emit(
            "credits.expiring",
            {
                "client_id": str(lot.client_id),
                "lot_id": str(lot.id),
                "credits": lot.remaining,
                "expires_at": lot.expires_at.isoformat(),
            },
        )
    return len(rows)


async def ledger_mismatches(uow: UnitOfWork) -> list[dict[str, Any]]:
    return [dict(r._mapping) for r in await repository.ledger_mismatches(uow)]


# ---------------------------------------------------------------- use cases: packages


def _pkg_out(row: Any) -> PackageOut:
    return PackageOut.model_validate(row._mapping)


async def list_packages(db: Database, principal: Principal, *, include_inactive: bool) -> list[PackageOut]:
    show_all = include_inactive and principal.role == "owner"
    async with db.tenant(principal.studio_id) as uow:
        return [_pkg_out(r) for r in await repository.list_packages(uow, include_inactive=show_all)]


async def get_package(db: Database, principal: Principal, package_id: uuid.UUID) -> PackageOut:
    async with db.tenant(principal.studio_id) as uow:
        row = await repository.get_package(uow, package_id)
    if row is None or (not row.active and principal.role != "owner"):
        raise not_found("Package")
    return _pkg_out(row)


async def create_package(db: Database, principal: Principal, data: PackageIn) -> PackageOut:
    async with db.tenant(principal.studio_id) as uow:
        row = await repository.insert_package(uow, data.model_dump())
        out = _pkg_out(row)
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="package.created",
            entity="package",
            entity_id=out.id,
            after=out.model_dump(),
        )
        return out


async def update_package(db: Database, principal: Principal, package_id: uuid.UUID, data: PackagePatch) -> PackageOut:
    fields = data.model_dump(exclude_unset=True)
    if any(v is None for v in fields.values()):
        raise AppError("VALIDATION_ERROR", "Fields cannot be null")
    async with db.tenant(principal.studio_id) as uow:
        before = await repository.get_package(uow, package_id)
        if before is None:
            raise not_found("Package")
        if not fields:
            return _pkg_out(before)
        row = await repository.update_package(uow, package_id, fields)
        out = _pkg_out(row)
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="package.updated",
            entity="package",
            entity_id=package_id,
            before=_pkg_out(before).model_dump(),
            after=out.model_dump(),
        )
        return out


async def deactivate_package(db: Database, principal: Principal, package_id: uuid.UUID) -> None:
    """Packages are never hard-deleted: past purchases reference them."""
    async with db.tenant(principal.studio_id) as uow:
        before = await repository.get_package(uow, package_id)
        if before is None:
            raise not_found("Package")
        await repository.update_package(uow, package_id, {"active": False})
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="package.deactivated",
            entity="package",
            entity_id=package_id,
            before={"active": before.active},
            after={"active": False},
        )


# ---------------------------------------------------------------- use cases: purchases


async def purchase_in_uow(uow: UnitOfWork, principal: Principal, data: PurchaseIn, now: datetime) -> PurchaseOut:
    """Rule 10 + 12: purchase, lot and ``+credits purchase`` ledger row in one transaction."""
    ctx = await studios.current(uow)
    await studios.require_client(uow, data.client_id)
    pkg = await repository.get_package(uow, data.package_id)
    if pkg is None or not pkg.active:
        raise not_found("Package")
    purchase = await repository.insert_purchase(
        uow,
        client_id=data.client_id,
        package_id=pkg.id,
        amount_cop=pkg.price_cop,
        method=data.method,
        sold_by=principal.user_id,
        note=data.note,
        created_at=now,
    )
    lot = await repository.insert_lot(
        uow,
        client_id=data.client_id,
        purchase_id=purchase.id,
        granted=pkg.credits,
        expires_at=lot_expires_at(now, pkg.validity_days, ctx.timezone),
        created_at=now,
    )
    await record(
        uow,
        client_id=data.client_id,
        lot_id=lot.id,
        delta=pkg.credits,
        reason="purchase",
        now=now,
        actor_id=principal.user_id,
    )
    await audit.record(
        uow,
        actor_id=principal.user_id,
        action="purchase.created",
        entity="purchase",
        entity_id=purchase.id,
        after={"client_id": data.client_id, "package": pkg.name, "amount_cop": pkg.price_cop, "method": data.method},
    )
    await uow.emit(
        "purchase.created",
        {
            "client_id": str(data.client_id),
            "purchase_id": str(purchase.id),
            "package_name": pkg.name,
            "credits": pkg.credits,
            "amount_cop": pkg.price_cop,
            "expires_at": lot.expires_at.isoformat(),
        },
    )
    out = PurchaseOut.model_validate(purchase._mapping)
    out.lot = _lot_out(lot, now)
    out.package_name = pkg.name
    out.credits = pkg.credits
    return out


async def list_purchases(
    db: Database, principal: Principal, *, client_id: uuid.UUID | None, cursor: str | None, limit: int | None
) -> Page[PurchaseOut]:
    size = clamp_limit(limit)
    async with db.tenant(principal.studio_id) as uow:
        rows = await repository.list_purchases(uow, client_id=client_id, limit=size, after=decode_cursor(cursor))
    items = [PurchaseOut.model_validate(r._mapping) for r in rows[:size]]
    nxt = encode_cursor(rows[size - 1].created_at, rows[size - 1].id) if len(rows) > size else None
    return Page[PurchaseOut](items=items, next_cursor=nxt)


async def my_credits(db: Database, principal: Principal, clock: Clock) -> CreditsOut:
    async with db.tenant(principal.studio_id) as uow:
        return await client_credits(uow, principal.user_id, clock.now())


async def my_ledger(
    db: Database, principal: Principal, *, cursor: str | None, limit: int | None
) -> Page[LedgerEntryOut]:
    async with db.tenant(principal.studio_id) as uow:
        return await ledger(uow, principal.user_id, cursor=cursor, limit=limit)
