from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class WaitlistEntryOut(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    status: str
    position: int
    queue_position: int | None = None
    offer_expires_at: datetime | None


class MyWaitlistOut(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    status: str
    queue_position: int
    offer_expires_at: datetime | None
    starts_at: datetime
    ends_at: datetime
    class_name: str
    color: str
    coach_name: str | None
