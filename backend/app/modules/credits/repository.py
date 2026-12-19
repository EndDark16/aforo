from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from app.core.db import UnitOfWork

_PKG_COLS = "id, name, credits, validity_days, price_cop, active, created_at"
_LOT_COLS = "id, client_id, purchase_id, granted, remaining, expires_at, created_at"


# ------------------------------------------------------------------ packages


async def list_packages(uow: UnitOfWork, *, include_inactive: bool) -> list[Row[Any]]:
    where = "" if include_inactive else "WHERE active"
    return await uow.all(f"SELECT {_PKG_COLS} FROM packages {where} ORDER BY price_cop, name")


async def get_package(uow: UnitOfWork, package_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_PKG_COLS} FROM packages WHERE id = :id", {"id": package_id})


async def insert_package(uow: UnitOfWork, fields: dict[str, Any]) -> Row[Any]:
    return await uow.one(
        "INSERT INTO packages (studio_id, name, credits, validity_days, price_cop, active) "
        "VALUES (:sid, :name, :credits, :validity_days, :price_cop, :active) "
        f"RETURNING {_PKG_COLS}",
        {"sid": uow.studio_id, "active": True, **fields},
    )


async def update_package(uow: UnitOfWork, package_id: uuid.UUID, fields: dict[str, Any]) -> Row[Any] | None:
    sets = ", ".join(f"{k} = :{k}" for k in fields)
    return await uow.first(
        f"UPDATE packages SET {sets} WHERE id = :id RETURNING {_PKG_COLS}", {**fields, "id": package_id}
    )


# ------------------------------------------------------------------ purchases and lots


async def insert_purchase(
    uow: UnitOfWork,
    *,
    client_id: uuid.UUID,
    package_id: uuid.UUID,
    amount_cop: int,
    method: str,
    sold_by: uuid.UUID,
    note: str | None,
    created_at: datetime,
) -> Row[Any]:
    return await uow.one(
        "INSERT INTO purchases (studio_id, client_id, package_id, amount_cop, method, sold_by, note, created_at) "
        "VALUES (:sid, :cid, :pid, :amount, :method, :seller, :note, :at) "
        "RETURNING id, client_id, package_id, amount_cop, method, sold_by, note, created_at",
        {
            "sid": uow.studio_id,
            "cid": client_id,
            "pid": package_id,
            "amount": amount_cop,
            "method": method,
            "seller": sold_by,
            "note": note,
            "at": created_at,
        },
    )


async def list_purchases(
    uow: UnitOfWork, *, client_id: uuid.UUID | None, limit: int, after: tuple[datetime, uuid.UUID] | None
) -> list[Row[Any]]:
    clauses = ["TRUE"]
    params: dict[str, Any] = {"limit": limit + 1}
    if client_id is not None:
        clauses.append("p.client_id = :cid")
        params["cid"] = client_id
    if after is not None:
        clauses.append("(p.created_at, p.id) < (:at, :pid)")
        params.update(at=after[0], pid=after[1])
    return await uow.all(
        "SELECT p.id, p.client_id, p.package_id, p.amount_cop, p.method, p.sold_by, p.note, p.created_at, "
        "pk.name AS package_name, pk.credits, c.full_name AS client_name, s.full_name AS seller_name "
        "FROM purchases p JOIN packages pk ON pk.id = p.package_id "
        "JOIN users c ON c.id = p.client_id JOIN users s ON s.id = p.sold_by "
        f"WHERE {' AND '.join(clauses)} ORDER BY p.created_at DESC, p.id DESC LIMIT :limit",
        params,
    )


async def insert_lot(
    uow: UnitOfWork,
    *,
    client_id: uuid.UUID,
    purchase_id: uuid.UUID | None,
    granted: int,
    expires_at: datetime,
    created_at: datetime,
) -> Row[Any]:
    return await uow.one(
        "INSERT INTO credit_lots (studio_id, client_id, purchase_id, granted, remaining, expires_at, created_at) "
        f"VALUES (:sid, :cid, :pid, :g, :g, :exp, :at) RETURNING {_LOT_COLS}",
        {"sid": uow.studio_id, "cid": client_id, "pid": purchase_id, "g": granted, "exp": expires_at, "at": created_at},
    )


async def insert_ledger(
    uow: UnitOfWork,
    *,
    client_id: uuid.UUID,
    lot_id: uuid.UUID,
    delta: int,
    reason: str,
    booking_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    note: str | None,
    created_at: datetime,
) -> None:
    await uow.execute(
        "INSERT INTO credit_ledger "
        "(studio_id, client_id, lot_id, delta, reason, booking_id, actor_id, note, created_at) "
        "VALUES (:sid, :cid, :lot, :delta, :reason, :bid, :actor, :note, :at)",
        {
            "sid": uow.studio_id,
            "cid": client_id,
            "lot": lot_id,
            "delta": delta,
            "reason": reason,
            "bid": booking_id,
            "actor": actor_id,
            "note": note,
            "at": created_at,
        },
    )


async def consume_one(uow: UnitOfWork, client_id: uuid.UUID, now: datetime) -> uuid.UUID | None:
    """Atomically take one credit from the live lot that expires first (rule 3)."""
    row = await uow.first(
        "UPDATE credit_lots SET remaining = remaining - 1 "
        "WHERE id = (SELECT id FROM credit_lots "
        "            WHERE client_id = :cid AND remaining > 0 AND expires_at > :now "
        "            ORDER BY expires_at, created_at LIMIT 1 FOR UPDATE) "
        "RETURNING id",
        {"cid": client_id, "now": now},
    )
    return None if row is None else row.id


async def lock_lot(uow: UnitOfWork, lot_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_LOT_COLS} FROM credit_lots WHERE id = :id FOR UPDATE", {"id": lot_id})


async def add_to_lot(uow: UnitOfWork, lot_id: uuid.UUID, amount: int, expires_at: datetime | None = None) -> None:
    if expires_at is None:
        await uow.execute(
            "UPDATE credit_lots SET remaining = remaining + :n WHERE id = :id", {"n": amount, "id": lot_id}
        )
    else:
        await uow.execute(
            "UPDATE credit_lots SET remaining = remaining + :n, expires_at = :exp WHERE id = :id",
            {"n": amount, "id": lot_id, "exp": expires_at},
        )


async def client_lots(uow: UnitOfWork, client_id: uuid.UUID) -> list[Row[Any]]:
    """The client's lots with the package each came from (audit I11), latest expiry first."""
    return await uow.all(
        "SELECT l.id, l.client_id, l.purchase_id, l.granted, l.remaining, l.expires_at, l.created_at, "
        "p.name AS package_name, pu.created_at AS purchased_at "
        "FROM credit_lots l LEFT JOIN purchases pu ON pu.id = l.purchase_id "
        "LEFT JOIN packages p ON p.id = pu.package_id "
        "WHERE l.client_id = :cid ORDER BY l.expires_at DESC, l.created_at DESC",
        {"cid": client_id},
    )


async def live_balance(uow: UnitOfWork, client_id: uuid.UUID, now: datetime) -> int:
    value = await uow.scalar(
        "SELECT coalesce(sum(remaining), 0) FROM credit_lots WHERE client_id = :cid AND expires_at > :now",
        {"cid": client_id, "now": now},
    )
    return int(value)


async def ledger_page(
    uow: UnitOfWork, client_id: uuid.UUID, *, limit: int, after: tuple[datetime, uuid.UUID] | None
) -> list[Row[Any]]:
    clauses = ["l.client_id = :cid"]
    params: dict[str, Any] = {"cid": client_id, "limit": limit + 1}
    if after is not None:
        # Ties on created_at are ordered by insertion (seq), never by the random id.
        clauses.append("(l.created_at, l.seq) < (:at, (SELECT seq FROM credit_ledger WHERE id = :lid))")
        params.update(at=after[0], lid=after[1])
    return await uow.all(
        "SELECT l.id, l.lot_id, l.delta, l.reason, l.booking_id, l.note, l.created_at, "
        "ct.name AS class_name, s.starts_at AS session_starts_at "
        "FROM credit_ledger l "
        "LEFT JOIN bookings b ON b.id = l.booking_id "
        "LEFT JOIN class_sessions s ON s.id = b.session_id "
        "LEFT JOIN class_types ct ON ct.id = s.class_type_id "
        f"WHERE {' AND '.join(clauses)} ORDER BY l.created_at DESC, l.seq DESC LIMIT :limit",
        params,
    )


async def expired_lots_batch(uow: UnitOfWork, now: datetime, limit: int) -> list[Row[Any]]:
    return await uow.all(
        f"SELECT {_LOT_COLS} FROM credit_lots WHERE remaining > 0 AND expires_at <= :now "
        "ORDER BY expires_at LIMIT :limit FOR UPDATE SKIP LOCKED",
        {"now": now, "limit": limit},
    )


async def zero_lot(uow: UnitOfWork, lot_id: uuid.UUID) -> None:
    await uow.execute("UPDATE credit_lots SET remaining = 0 WHERE id = :id", {"id": lot_id})


async def lots_needing_reminder(uow: UnitOfWork, now: datetime, until: datetime, limit: int) -> list[Row[Any]]:
    return await uow.all(
        f"SELECT {_LOT_COLS} FROM credit_lots "
        "WHERE remaining > 0 AND expires_at > :now AND expires_at <= :until AND reminder_sent_at IS NULL "
        "ORDER BY expires_at LIMIT :limit FOR UPDATE SKIP LOCKED",
        {"now": now, "until": until, "limit": limit},
    )


async def mark_reminded(uow: UnitOfWork, lot_id: uuid.UUID, now: datetime) -> None:
    await uow.execute("UPDATE credit_lots SET reminder_sent_at = :now WHERE id = :id", {"now": now, "id": lot_id})


async def ledger_mismatches(uow: UnitOfWork) -> list[Row[Any]]:
    """Clients of the current studio whose ledger sum differs from their lots (rule 12)."""
    return await uow.all(
        "WITH l AS (SELECT client_id, sum(delta) AS s FROM credit_ledger GROUP BY client_id), "
        "     k AS (SELECT client_id, sum(remaining) AS s FROM credit_lots GROUP BY client_id) "
        "SELECT coalesce(l.client_id, k.client_id) AS client_id, coalesce(l.s, 0) AS ledger_sum, "
        "       coalesce(k.s, 0) AS lots_sum "
        "FROM l FULL OUTER JOIN k ON k.client_id = l.client_id "
        "WHERE coalesce(l.s, 0) <> coalesce(k.s, 0)"
    )
