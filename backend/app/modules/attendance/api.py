from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.core.http import errors
from app.core.tenancy import ClockDep, DbDep, StaffDep
from app.modules.attendance import service
from app.modules.attendance.schemas import AttendanceIn, AttendanceOut

router = APIRouter(tags=["attendance"])


@router.post(
    "/v1/sessions/{session_id}/attendance",
    response_model=AttendanceOut,
    responses=errors("NOT_FOUND", "FORBIDDEN", "INVALID_STATE_TRANSITION"),
    summary="Mark attendance: {booking_id: 'attended' | 'no_show'}",
)
async def mark_attendance(
    db: DbDep, clock: ClockDep, principal: StaffDep, session_id: uuid.UUID, body: AttendanceIn
) -> AttendanceOut:
    return await service.mark(db, principal, session_id, body.root, clock)
