from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.core.pagination import Page
from app.core.tenancy import DbDep, PrincipalDep
from app.modules.notifications import service
from app.modules.notifications.schemas import NotificationOut

router = APIRouter(tags=["notifications"])


@router.get("/v1/notifications/me", response_model=Page[NotificationOut], summary="My demo inbox")
async def my_inbox(
    db: DbDep,
    principal: PrincipalDep,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> Page[NotificationOut]:
    return await service.my_inbox(db, principal, cursor=cursor, limit=limit)
