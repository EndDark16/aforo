from __future__ import annotations

import uuid
from datetime import datetime, time

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


HexColor = Field(default="#0f766e", pattern=r"^#[0-9a-fA-F]{6}$")


class ClassTypeIn(_Strict):
    name: str = Field(min_length=2, max_length=80, examples=["Spinning"])
    description: str | None = Field(default=None, max_length=1000)
    default_capacity: int = Field(gt=0, le=500, examples=[12])
    duration_min: int = Field(ge=15, le=240, examples=[45])
    color: str = HexColor


class ClassTypePatch(_Strict):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=1000)
    default_capacity: int | None = Field(default=None, gt=0, le=500)
    duration_min: int | None = Field(default=None, ge=15, le=240)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    active: bool | None = None


class ClassTypeOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    default_capacity: int
    duration_min: int
    color: str
    active: bool


class TemplateIn(_Strict):
    class_type_id: uuid.UUID
    weekday: int = Field(ge=0, le=6, description="0 = Monday ... 6 = Sunday")
    start_time: time = Field(description="Local studio time", examples=["18:00"])
    coach_id: uuid.UUID | None = None
    capacity: int | None = Field(default=None, gt=0, le=500, description="Defaults to the class capacity")


class TemplatePatch(_Strict):
    weekday: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    coach_id: uuid.UUID | None = None
    capacity: int | None = Field(default=None, gt=0, le=500)
    active: bool | None = None


class TemplateOut(BaseModel):
    id: uuid.UUID
    class_type_id: uuid.UUID
    weekday: int
    start_time: time
    coach_id: uuid.UUID | None
    capacity: int
    active: bool
    class_name: str | None = None
    duration_min: int | None = None
    color: str | None = None
    coach_name: str | None = None


class GenerateIn(_Strict):
    weeks: int = Field(ge=1, le=8, examples=[4])
    # Count what would be created without creating it, for the button label (audit I14).
    dry_run: bool = False


class GenerateOut(BaseModel):
    created: int
    skipped_existing: int
    from_date: str
    to_date: str


class SessionOut(BaseModel):
    id: uuid.UUID
    class_type_id: uuid.UUID
    class_name: str
    color: str
    template_id: uuid.UUID | None
    coach_id: uuid.UUID | None
    coach_name: str | None
    starts_at: datetime
    ends_at: datetime
    capacity: int
    booked_count: int
    spots_left: int
    status: str
    attendance_taken: bool
    booking_opens_at: datetime | None = None
    booking_closes_at: datetime | None = None
    my_booking_id: uuid.UUID | None = None
    my_booking_status: str | None = None
    my_waitlist_id: uuid.UUID | None = None
    my_waitlist_status: str | None = None
    my_waitlist_position: int | None = None
    my_offer_expires_at: datetime | None = None
    waitlist_count: int | None = None
