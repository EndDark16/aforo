"""Pure credit rules: lot expiry, FIFO selection and refund decisions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

LedgerReason = Literal[
    "purchase",
    "booking",
    "refund",
    "refund_skipped_expired",
    "no_show",
    "expire",
    "studio_cancel_refund",
    "adjustment",
]

END_OF_DAY = time(23, 59, 59)


def end_of_local_day(day: date, timezone: str) -> datetime:
    """23:59:59 local time of ``day`` in the studio timezone, expressed in UTC."""
    local = datetime.combine(day, END_OF_DAY, tzinfo=ZoneInfo(timezone))
    return local.astimezone(UTC)


def lot_expires_at(purchased_at: datetime, validity_days: int, timezone: str) -> datetime:
    """Rule 10: a lot expires at the end of the local day ``purchase_date + validity_days``."""
    if validity_days <= 0:
        raise ValueError("validity_days must be positive")
    local_purchase_date = purchased_at.astimezone(ZoneInfo(timezone)).date()
    return end_of_local_day(local_purchase_date + timedelta(days=validity_days), timezone)


def courtesy_expiry(current_expiry: datetime, now: datetime, timezone: str) -> datetime:
    """Rule 14: a refunded lot that already expired lives until the end of the next local day."""
    tomorrow = now.astimezone(ZoneInfo(timezone)).date() + timedelta(days=1)
    return max(current_expiry, end_of_local_day(tomorrow, timezone))


def is_lot_live(expires_at: datetime, now: datetime) -> bool:
    return expires_at > now


@dataclass(frozen=True, slots=True)
class LotView:
    id: uuid.UUID
    remaining: int
    expires_at: datetime
    created_at: datetime


def pick_lot(lots: list[LotView], now: datetime) -> LotView | None:
    """Rule 3: the live lot with credits that expires first (ties broken by creation)."""
    candidates = [lot for lot in lots if lot.remaining > 0 and is_lot_live(lot.expires_at, now)]
    if not candidates:
        return None
    return min(candidates, key=lambda lot: (lot.expires_at, lot.created_at))


def live_balance(lots: list[LotView], now: datetime) -> int:
    return sum(lot.remaining for lot in lots if is_lot_live(lot.expires_at, now))
