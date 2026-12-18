"""Public studio lookups for the sign-in and studio pages (no session needed)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.core.http import errors
from app.core.tenancy import ClockDep, DbDep, SettingsDep
from app.modules.identity.api import client_ip
from app.modules.studios import service
from app.modules.studios.schemas import PublicStudioOut

router = APIRouter(prefix="/v1/public/studios", tags=["studio"])


def _limit(request: Request, settings: SettingsDep, clock: ClockDep) -> None:
    request.app.state.public_limiter.hit(f"public:{client_ip(request, settings)}", clock.now())


@router.get(
    "",
    response_model=list[PublicStudioOut],
    responses=errors("RATE_LIMITED"),
    summary="Find studios by name, for the sign-in page",
)
async def search_studios(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    clock: ClockDep,
    q: Annotated[str, Query(min_length=2, max_length=60)],
) -> list[PublicStudioOut]:
    _limit(request, settings, clock)
    return await service.search_public(db, q)


@router.get(
    "/{slug}",
    response_model=PublicStudioOut,
    responses=errors("NOT_FOUND", "RATE_LIMITED"),
    summary="Name of an active studio, for its public page",
)
async def get_public_studio(
    request: Request, db: DbDep, settings: SettingsDep, clock: ClockDep, slug: str
) -> PublicStudioOut:
    _limit(request, settings, clock)
    return await service.public_studio(db, slug)
