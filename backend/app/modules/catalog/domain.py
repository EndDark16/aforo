"""Pure catalog rules: weekly schedule expansion with timezone-correct UTC instants."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.errors import AppError

MAX_GENERATE_WEEKS = 8


@dataclass(frozen=True, slots=True)
class TemplateSpec:
    id: uuid.UUID
    class_type_id: uuid.UUID
    weekday: int  # 0 = Monday ... 6 = Sunday (ISO weekday - 1)
    start_time: time
    duration_min: int
    capacity: int
    coach_id: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class Occurrence:
    template_id: uuid.UUID
    class_type_id: uuid.UUID
    coach_id: uuid.UUID | None
    starts_at: datetime
    ends_at: datetime
    capacity: int


def local_to_utc(day: date, at: time, timezone: str) -> datetime:
    """Convert a local wall-clock time to UTC.

    Ambiguous times (clocks going back) resolve to the first occurrence. Non-existent
    times (clocks going forward) are moved forward by the size of the gap, which is
    what people expect from "the 2:30 class" on a DST-change day.
    """
    # PEP 495: with fold=0 an ambiguous time takes the pre-transition (first) offset and
    # a non-existent time is interpreted with the pre-gap offset, i.e. pushed past the gap.
    local = datetime.combine(day, at, tzinfo=ZoneInfo(timezone)).replace(fold=0)
    return local.astimezone(UTC)


def from_day_start(day: date, timezone: str) -> datetime:
    """Local midnight of ``day`` in UTC."""
    return local_to_utc(day, time(0, 0), timezone)


def validate_weeks(weeks: int) -> None:
    if not 1 <= weeks <= MAX_GENERATE_WEEKS:
        raise AppError("VALIDATION_ERROR", f"weeks must be between 1 and {MAX_GENERATE_WEEKS}")


def expand_templates(
    templates: list[TemplateSpec],
    *,
    from_day: date,
    weeks: int,
    timezone: str,
    not_before: datetime,
) -> list[Occurrence]:
    """Occurrences for ``weeks`` weeks starting at ``from_day`` (inclusive), skipping the past."""
    validate_weeks(weeks)
    result: list[Occurrence] = []
    for offset in range(weeks * 7):
        day = from_day + timedelta(days=offset)
        for tpl in templates:
            if day.weekday() != tpl.weekday:
                continue
            starts = local_to_utc(day, tpl.start_time, timezone)
            if starts < not_before:
                continue
            result.append(
                Occurrence(
                    template_id=tpl.id,
                    class_type_id=tpl.class_type_id,
                    coach_id=tpl.coach_id,
                    starts_at=starts,
                    ends_at=starts + timedelta(minutes=tpl.duration_min),
                    capacity=tpl.capacity,
                )
            )
    result.sort(key=lambda occ: (occ.starts_at, str(occ.template_id)))
    return result
