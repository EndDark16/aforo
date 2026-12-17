"""Pure audit helpers: JSON-safe snapshots and minimal diffs."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from enum import Enum
from typing import Any

_SECRET_FIELDS = {"password", "password_hash", "token", "token_hash"}


def to_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items() if str(k) not in _SECRET_FIELDS}
    if isinstance(value, list | tuple | set):
        return [to_jsonable(v) for v in value]
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    return value


def diff(
    before: dict[str, Any] | None, after: dict[str, Any] | None
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Keep only changed keys so audit rows stay small and readable."""
    if before is None or after is None:
        return to_jsonable(before), to_jsonable(after)
    keys = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    return (
        to_jsonable({k: before.get(k) for k in sorted(keys)}),
        to_jsonable({k: after.get(k) for k in sorted(keys)}),
    )
