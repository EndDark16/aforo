from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Request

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
