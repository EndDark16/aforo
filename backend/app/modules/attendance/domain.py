"""Pure attendance rules: no-show blocking and session closing outcome."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from app.modules.studios.domain import StudioPolicies

AttendanceMark = Literal["attended", "no_show"]


def block_until_after_no_show(*, no_shows_in_window: int, now: datetime, policies: StudioPolicies) -> datetime | None:
    """Rule 7: block when the client reaches ``no_show_limit`` within the window."""
    if not policies.block_enabled:
        return None
    if no_shows_in_window >= policies.no_show_limit:
        return now + timedelta(days=policies.block_days)
    return None


def no_show_window_start(now: datetime, policies: StudioPolicies) -> datetime:
    return now - timedelta(days=policies.no_show_window_days)


def close_due_at(ends_at: datetime, policies: StudioPolicies) -> datetime:
    return ends_at + timedelta(minutes=policies.session_close_after_minutes)


def is_close_due(ends_at: datetime, now: datetime, policies: StudioPolicies) -> bool:
    return now >= close_due_at(ends_at, policies)


def unmarked_outcome(attendance_taken: bool) -> AttendanceMark:
    """Rule 13: unmarked bookings become no-shows only if the coach took attendance."""
    return "no_show" if attendance_taken else "attended"
