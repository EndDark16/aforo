from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.studios.domain import StudioPolicies


class StudioOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    timezone: str
    policies: StudioPolicies
    active: bool


class PoliciesPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cancel_cutoff_hours: int | None = Field(default=None, ge=0, le=72)
    offer_ttl_minutes: int | None = Field(default=None, ge=5, le=720)
    booking_opens_days: int | None = Field(default=None, ge=1, le=60)
    booking_closes_minutes: int | None = Field(default=None, ge=0, le=1440)
    no_show_limit: int | None = Field(default=None, ge=1, le=20)
    no_show_window_days: int | None = Field(default=None, ge=1, le=365)
    block_days: int | None = Field(default=None, ge=1, le=90)
    block_enabled: bool | None = None
    session_close_after_minutes: int | None = Field(default=None, ge=0, le=1440)


class StudioPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)
    policies: PoliciesPatch | None = None


class MemberOut(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    phone: str | None
    role: str
    active: bool
    blocked_until: datetime | None
    is_demo: bool
    created_at: datetime
    # Filled in the client list (audit I8): what the front desk looks for at a glance.
    credits_available: int | None = None
    next_expiry: datetime | None = None
    last_visit: datetime | None = None


class PublicStudioOut(BaseModel):
    """What anyone may know about a studio: the name shown on its page and its link."""

    name: str
    slug: str
