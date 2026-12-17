from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class JobRunOut(BaseModel):
    id: uuid.UUID
    name: str
    status: str
    items: int
    started_at: datetime
