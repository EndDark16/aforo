from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class AuditEntryOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    action: str
    entity: str
    entity_id: uuid.UUID | None
    actor_id: uuid.UUID | None
    actor_name: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    # A sentence for people; before/after stay as the technical data behind it (audit I15).
    summary: str = ""
    subject_name: str | None = None


AuditKind = Literal[
    "bookings", "attendance", "waitlist", "sales", "clients", "schedule", "packages", "team", "settings", "security"
]


class AuditPersonOut(BaseModel):
    id: uuid.UUID
    full_name: str
