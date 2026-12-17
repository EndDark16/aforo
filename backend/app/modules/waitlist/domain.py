"""Pure waitlist rules: offer timing and entry status transitions."""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum

from app.core.errors import AppError
from app.modules.studios.domain import StudioPolicies


class WaitlistStatus(StrEnum):
    WAITING = "waiting"
    OFFERED = "offered"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    LEFT = "left"


_TRANSITIONS: dict[WaitlistStatus, frozenset[WaitlistStatus]] = {
    WaitlistStatus.WAITING: frozenset({WaitlistStatus.OFFERED, WaitlistStatus.LEFT, WaitlistStatus.EXPIRED}),
    WaitlistStatus.OFFERED: frozenset({WaitlistStatus.ACCEPTED, WaitlistStatus.EXPIRED, WaitlistStatus.LEFT}),
    WaitlistStatus.ACCEPTED: frozenset(),
    WaitlistStatus.EXPIRED: frozenset(),
    WaitlistStatus.LEFT: frozenset(),
}


def can_transition(current: WaitlistStatus, target: WaitlistStatus) -> bool:
    return target in _TRANSITIONS[current]


def ensure_transition(current: WaitlistStatus, target: WaitlistStatus) -> None:
    if not can_transition(current, target):
        raise AppError(
            "INVALID_STATE_TRANSITION",
            f"Waitlist entry cannot go from {current.value} to {target.value}",
        )


def offer_deadline(starts_at: datetime, policies: StudioPolicies) -> datetime:
    return starts_at - timedelta(minutes=policies.booking_closes_minutes)


def has_useful_time(starts_at: datetime, now: datetime, policies: StudioPolicies) -> bool:
    """Rule 8: an offer only makes sense while booking is still open."""
    return now < offer_deadline(starts_at, policies)


def offer_expires_at(starts_at: datetime, now: datetime, policies: StudioPolicies) -> datetime:
    """Rule 8: min(now + offer_ttl, starts_at - booking_closes)."""
    return min(now + timedelta(minutes=policies.offer_ttl_minutes), offer_deadline(starts_at, policies))


def is_offer_live(status: str, expires_at: datetime | None, now: datetime) -> bool:
    return status == WaitlistStatus.OFFERED and expires_at is not None and expires_at > now
