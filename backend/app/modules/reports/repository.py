"""Read-only reporting queries (a read model that may join other modules' tables)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from app.core.db import UnitOfWork


async def occupancy(uow: UnitOfWork, *, since: datetime, until: datetime, tz: str) -> list[Row[Any]]:
    return await uow.all(
        "SELECT (extract(isodow FROM starts_at AT TIME ZONE :tz)::int - 1) AS weekday, "
        "extract(hour FROM starts_at AT TIME ZONE :tz)::int AS hour, "
        "avg(least(booked_count::numeric / capacity, 1)) AS avg_occupancy, count(*) AS sessions "
        "FROM class_sessions WHERE status <> 'cancelled' AND starts_at >= :since AND starts_at < :until "
        "GROUP BY 1, 2",
        {"since": since, "until": until, "tz": tz},
    )


async def revenue_by_month(uow: UnitOfWork, *, since: datetime, tz: str) -> list[Row[Any]]:
    return await uow.all(
        "SELECT to_char(created_at AT TIME ZONE :tz, 'YYYY-MM') AS month, sum(amount_cop) AS amount "
        "FROM purchases WHERE created_at >= :since GROUP BY 1",
        {"since": since, "tz": tz},
    )


async def revenue_by_package(uow: UnitOfWork, *, since: datetime) -> list[Row[Any]]:
    return await uow.all(
        "SELECT pk.id AS package_id, pk.name, count(*) AS sales, sum(p.amount_cop) AS amount_cop "
        "FROM purchases p JOIN packages pk ON pk.id = p.package_id "
        "WHERE p.created_at >= :since GROUP BY pk.id, pk.name ORDER BY amount_cop DESC",
        {"since": since},
    )


async def no_shows_by_client(uow: UnitOfWork, *, since: datetime) -> list[Row[Any]]:
    return await uow.all(
        "SELECT b.client_id, u.full_name, count(*) AS no_shows, max(m.blocked_until) AS blocked_until "
        "FROM bookings b JOIN class_sessions s ON s.id = b.session_id JOIN users u ON u.id = b.client_id "
        "LEFT JOIN studio_members m ON m.user_id = b.client_id "
        "WHERE b.status = 'no_show' AND s.starts_at >= :since GROUP BY b.client_id, u.full_name "
        "ORDER BY no_shows DESC, u.full_name LIMIT 50",
        {"since": since},
    )


async def no_shows_by_class(uow: UnitOfWork, *, since: datetime) -> list[Row[Any]]:
    return await uow.all(
        "SELECT ct.id AS class_type_id, ct.name, "
        "count(*) FILTER (WHERE b.status = 'no_show') AS no_shows, "
        "count(*) FILTER (WHERE b.status IN ('attended', 'no_show')) AS total "
        "FROM bookings b JOIN class_sessions s ON s.id = b.session_id JOIN class_types ct ON ct.id = s.class_type_id "
        "WHERE s.starts_at >= :since GROUP BY ct.id, ct.name ORDER BY no_shows DESC, ct.name",
        {"since": since},
    )


async def expiring_lots(uow: UnitOfWork, *, now: datetime, until: datetime) -> list[Row[Any]]:
    return await uow.all(
        "SELECT l.id AS lot_id, l.client_id, u.full_name, u.phone, l.remaining, l.expires_at "
        "FROM credit_lots l JOIN users u ON u.id = l.client_id "
        "WHERE l.remaining > 0 AND l.expires_at > :now AND l.expires_at <= :until ORDER BY l.expires_at",
        {"now": now, "until": until},
    )


async def summary(
    uow: UnitOfWork,
    *,
    now: datetime,
    week_ago: datetime,
    day_start: datetime,
    day_end: datetime,
    month_start: datetime,
    prev_start: datetime,
    prev_end: datetime,
    since_30: datetime,
) -> Row[Any]:
    return await uow.one(
        "SELECT "
        " (SELECT count(*) FROM studio_members WHERE role = 'client' AND active) AS clients_total, "
        " (SELECT count(DISTINCT client_id) FROM credit_lots WHERE remaining > 0 AND expires_at > :now) "
        "   AS clients_with_credits, "
        " (SELECT count(*) FROM class_sessions WHERE status <> 'cancelled' AND starts_at >= :ds AND starts_at < :de) "
        "   AS sessions_today, "
        " (SELECT count(*) FROM bookings b JOIN class_sessions s ON s.id = b.session_id "
        "   WHERE b.status IN ('confirmed','attended','no_show') AND s.starts_at >= :ds AND s.starts_at < :de) "
        "   AS bookings_today, "
        " (SELECT coalesce(avg(least(booked_count::numeric / capacity, 1)), 0) FROM class_sessions "
        "   WHERE status <> 'cancelled' AND starts_at >= :wa AND starts_at < :now) AS occupancy_7d, "
        " (SELECT coalesce(sum(amount_cop), 0) FROM purchases WHERE created_at >= :ms) AS revenue_month, "
        " (SELECT count(*) FROM purchases WHERE created_at >= :ms) AS sales_month, "
        " (SELECT coalesce(sum(amount_cop), 0) FROM purchases WHERE created_at >= :ps AND created_at < :pe) "
        "   AS revenue_prev_month, "
        " (SELECT coalesce(avg(least(booked_count::numeric / capacity, 1)), 0) FROM class_sessions "
        "   WHERE status <> 'cancelled' AND starts_at >= :ms AND starts_at < :now) AS occupancy_month, "
        " (SELECT coalesce(avg(least(booked_count::numeric / capacity, 1)), 0) FROM class_sessions "
        "   WHERE status <> 'cancelled' AND starts_at >= :ps AND starts_at < :pe) AS occupancy_prev_month, "
        " (SELECT count(*) FROM bookings b JOIN class_sessions s ON s.id = b.session_id "
        "   WHERE b.status = 'no_show' AND s.starts_at >= :s30) AS no_shows_30d, "
        " (SELECT count(*) FROM waitlist_entries w JOIN class_sessions s ON s.id = w.session_id "
        "   WHERE w.status IN ('waiting','offered') AND s.starts_at > :now) AS waitlist_active",
        {
            "now": now,
            "wa": week_ago,
            "ds": day_start,
            "de": day_end,
            "ms": month_start,
            "ps": prev_start,
            "pe": prev_end,
            "s30": since_30,
        },
    )
