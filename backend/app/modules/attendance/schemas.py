from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field, RootModel

from app.modules.attendance.domain import AttendanceMark


class AttendanceIn(RootModel[dict[uuid.UUID, AttendanceMark]]):
    """Map of ``booking_id`` to ``"attended"`` or ``"no_show"``."""

    root: dict[uuid.UUID, AttendanceMark] = Field(
        min_length=1,
        max_length=500,
        examples=[{"3f2b6c1e-8d4a-4e8b-9a51-2f0c3d7e9b10": "attended"}],
    )


class AttendanceOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: uuid.UUID
    marked: int
    clients_blocked: list[uuid.UUID]
