from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class NotificationOut(BaseModel):
    id: uuid.UUID
    template: str
    subject: str
    body_text: str
    body_html: str
    status: str
    sent_at: datetime | None
    read_at: datetime | None = None
    created_at: datetime


class UnreadOut(BaseModel):
    unread: int
