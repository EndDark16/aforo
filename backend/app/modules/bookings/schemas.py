from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BookingIn(_Strict):
    session_id: uuid.UUID


class BookingOut(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    client_id: uuid.UUID
    status: str
    source: str
    created_at: datetime
    cancelled_at: datetime | None = None
    credits_available: int | None = None


class CancelOut(BaseModel):
    booking: BookingOut
    late: bool
    credit_refunded: bool
    seat_offered_to_waitlist: bool


class MyBookingOut(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    status: str
    source: str
    starts_at: datetime
    ends_at: datetime
    session_status: str
    class_name: str
    color: str
    coach_name: str | None
    cancelled_at: datetime | None
    late_cancel_from: datetime | None = None


class MyBookingsOut(BaseModel):
    upcoming: list[MyBookingOut]
    past: list[MyBookingOut]
    # More history behind this cursor (GET .../bookings/history).
    past_next_cursor: str | None = None


class SessionPatch(_Strict):
    capacity: int | None = Field(default=None, gt=0, le=500)
    coach_id: uuid.UUID | None = None
    starts_at: datetime | None = None


class RosterBookingOut(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    client_name: str
    client_phone: str | None
    status: str
    source: str
    created_at: datetime
    cancelled_at: datetime | None


class RosterWaitlistOut(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    client_name: str
    position: int
    status: str
    offer_expires_at: datetime | None


class RosterOut(BaseModel):
    bookings: list[RosterBookingOut]
    waitlist: list[RosterWaitlistOut]


class SessionCancelOut(BaseModel):
    session_id: uuid.UUID
    bookings_cancelled: int
    waitlist_expired: int
