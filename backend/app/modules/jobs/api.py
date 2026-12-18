from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request

from app.core.http import errors
from app.core.tenancy import ClockDep, DbDep, SettingsDep
from app.modules.jobs import service
from app.modules.jobs.domain import check_secret, parse_job
from app.modules.jobs.schemas import JobRunOut

router = APIRouter(tags=["internal"])


@router.post(
    "/internal/jobs/{name}",
    response_model=JobRunOut,
    responses=errors("NOT_FOUND"),
    summary="Run a sweep (cron only, X-Jobs-Secret required)",
)
async def run_job(
    request: Request,
    name: str,
    db: DbDep,
    clock: ClockDep,
    settings: SettingsDep,
    x_jobs_secret: Annotated[str | None, Header()] = None,
) -> JobRunOut:
    check_secret(x_jobs_secret, settings.jobs_secret)
    job = parse_job(name)
    demo_reset = getattr(request.app.state, "demo_reset", None) if settings.demo_mode else None
    return await service.run(db, job, clock, demo_reset=demo_reset)


@router.get(
    "/internal/demo-activity",
    response_model=dict[str, int],
    summary="Rows people created in the demo studio since a moment (cron only, X-Jobs-Secret required)",
)
async def demo_activity(
    db: DbDep,
    settings: SettingsDep,
    since: Annotated[datetime, Query(description="ISO 8601 timestamp with time zone")],
    x_jobs_secret: Annotated[str | None, Header()] = None,
) -> dict[str, int]:
    check_secret(x_jobs_secret, settings.jobs_secret)
    return await service.demo_activity(db, since)
