from __future__ import annotations

from fastapi import APIRouter

from app.core.tenancy import DbDep, OwnerDep, PrincipalDep
from app.modules.studios import service
from app.modules.studios.schemas import StudioOut, StudioPatch

router = APIRouter(prefix="/v1/studio", tags=["studio"])


@router.get("", response_model=StudioOut, summary="Current studio and its policies")
async def get_studio(db: DbDep, principal: PrincipalDep) -> StudioOut:
    return await service.get_studio(db, principal)


@router.patch("", response_model=StudioOut, summary="Update studio name, timezone or policies")
async def patch_studio(db: DbDep, principal: OwnerDep, body: StudioPatch) -> StudioOut:
    return await service.update_studio(db, principal, body)
