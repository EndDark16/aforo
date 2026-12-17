"""Studio policies (validated JSON stored in ``studios.policies``)."""

from __future__ import annotations

import re
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from pydantic import BaseModel, ConfigDict, Field

SLUG_RE = re.compile(r"^[a-z0-9-]{3,40}$")


class StudioPolicies(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cancel_cutoff_hours: int = Field(default=6, ge=0, le=72)
    offer_ttl_minutes: int = Field(default=30, ge=5, le=720)
    booking_opens_days: int = Field(default=7, ge=1, le=60)
    booking_closes_minutes: int = Field(default=60, ge=0, le=1440)
    no_show_limit: int = Field(default=3, ge=1, le=20)
    no_show_window_days: int = Field(default=30, ge=1, le=365)
    block_days: int = Field(default=7, ge=1, le=90)
    block_enabled: bool = True
    session_close_after_minutes: int = Field(default=120, ge=0, le=1440)


def load_policies(raw: dict[str, Any] | None) -> StudioPolicies:
    """Parse stored policies, filling defaults for keys added after the studio was created."""
    return StudioPolicies.model_validate(raw or {})


def is_valid_slug(slug: str) -> bool:
    return bool(SLUG_RE.fullmatch(slug))


def is_valid_timezone(name: str) -> bool:
    if name not in available_timezones():
        return False
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError:  # pragma: no cover - guarded by available_timezones
        return False
    return True
