"""Pure report shaping: month buckets and the occupancy heat map grid."""

from __future__ import annotations

from datetime import date


def last_months(today: date, count: int = 12) -> list[str]:
    """``YYYY-MM`` keys for the last ``count`` months, oldest first, ending in ``today``'s month."""
    keys: list[str] = []
    year, month = today.year, today.month
    for _ in range(count):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(keys))


def month_start(day: date) -> date:
    return day.replace(day=1)


def months_ago_start(today: date, months: int) -> date:
    year, month = today.year, today.month - months
    while month <= 0:
        year, month = year - 1, month + 12
    return date(year, month, 1)


def fill_months(keys: list[str], totals: dict[str, int]) -> list[dict[str, int | str]]:
    return [{"month": k, "amount_cop": int(totals.get(k, 0))} for k in keys]


def occupancy_rate(booked: int, capacity: int) -> float:
    if capacity <= 0:
        return 0.0
    return round(min(booked / capacity, 1.0), 4)


def heatmap_cells(rows: list[tuple[int, int, float, int]]) -> list[dict[str, float | int]]:
    """Rows are (weekday 0=Mon, hour, average occupancy 0..1, sessions); sorted for display."""
    return [
        {"weekday": wd, "hour": hour, "occupancy": round(avg, 4), "sessions": n} for wd, hour, avg, n in sorted(rows)
    ]
