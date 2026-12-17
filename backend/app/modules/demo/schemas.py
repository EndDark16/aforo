from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.modules.demo.domain import DemoRole


class DemoLoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: DemoRole
