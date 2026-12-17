"""Pure booking rules: booking window, cancellation outcome and status transitions."""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum

from app.core.errors import AppError
from app.modules.studios.domain import StudioPolicies


class BookingStatus(StrEnum):
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    CANCELLED_LATE = "cancelled_late"
    CANCELLED_BY_STUDIO = "cancelled_by_studio"
    ATTENDED = "attended"
    NO_SHOW = "no_show"


_TRANSITIONS: dict[BookingStatus, frozenset[BookingStatus]] = {
    BookingStatus.CONFIRMED: frozenset(
        {
            BookingStatus.CANCELLED,
            BookingStatus.CANCELLED_LATE,
            BookingStatus.CANCELLED_BY_STUDIO,
            BookingStatus.ATTENDED,
            BookingStatus.NO_SHOW,
        }
    ),
    # Attendance can be corrected while the session is still open.
    BookingStatus.ATTENDED: frozenset({BookingStatus.NO_SHOW, BookingStatus.CANCELLED_BY_STUDIO}),
    BookingStatus.NO_SHOW: frozenset({BookingStatus.ATTENDED, BookingStatus.CANCELLED_BY_STUDIO}),
    BookingStatus.CANCELLED: frozenset(),
    BookingStatus.CANCELLED_LATE: frozenset(),
    BookingStatus.CANCELLED_BY_STUDIO: frozenset(),
}


def can_transition(current: BookingStatus, target: BookingStatus) -> bool:
    return target in _TRANSITIONS[current]


def ensure_transition(current: BookingStatus, target: BookingStatus) -> None:
    if not can_transition(current, target):
        raise AppError("INVALID_STATE_TRANSITION", f"Booking cannot go from {current.value} to {target.value}")


def booking_window(starts_at: datetime, policies: StudioPolicies) -> tuple[datetime, datetime]:
    """Rule 9: [opens, closes) interval in which a session can be booked."""
    opens = starts_at - timedelta(days=policies.booking_opens_days)
    closes = starts_at - timedelta(minutes=policies.booking_closes_minutes)
    return opens, closes


def is_within_booking_window(starts_at: datetime, now: datetime, policies: StudioPolicies) -> bool:
    opens, closes = booking_window(starts_at, policies)
    return opens <= now < closes


def ensure_bookable(*, status: str, starts_at: datetime, now: datetime, policies: StudioPolicies) -> None:
    if status != "scheduled":
        raise AppError("SESSION_NOT_BOOKABLE", "This session is not open for booking")
    if not is_within_booking_window(starts_at, now, policies):
        raise AppError("BOOKING_WINDOW_CLOSED", "Booking is not open for this session right now")


def is_on_time_cancellation(starts_at: datetime, now: datetime, policies: StudioPolicies) -> bool:
    """Rules 5 and 6: on time when at least ``cancel_cutoff_hours`` remain before start."""
    return starts_at - now >= timedelta(hours=policies.cancel_cutoff_hours)


def cancellation_status(starts_at: datetime, now: datetime, policies: StudioPolicies) -> BookingStatus:
    if is_on_time_cancellation(starts_at, now, policies):
        return BookingStatus.CANCELLED
    return BookingStatus.CANCELLED_LATE


def ensure_client_not_blocked(blocked_until: datetime | None, now: datetime) -> None:
    """Rule 7: a blocked client cannot book."""
    if blocked_until is not None and blocked_until > now:
        raise AppError(
            "CLIENT_BLOCKED",
            "You cannot book until the block ends",
            extra={"blocked_until": blocked_until.isoformat()},
        )
