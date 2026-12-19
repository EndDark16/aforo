from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.http import errors
from app.core.pagination import Page
from app.core.tenancy import ClockDep, DbDep, PrincipalDep
from app.modules.notifications import service
from app.modules.notifications.schemas import NotificationOut, UnreadOut

router = APIRouter(tags=["notifications"])


@router.get("/v1/notifications/me", response_model=Page[NotificationOut], summary="My demo inbox")
async def my_inbox(
    db: DbDep,
    principal: PrincipalDep,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> Page[NotificationOut]:
    return await service.my_inbox(db, principal, cursor=cursor, limit=limit)


@router.get("/v1/notifications/me/unread", response_model=UnreadOut, summary="How many inbox messages are unread")
async def my_unread(db: DbDep, principal: PrincipalDep) -> UnreadOut:
    return await service.unread_count(db, principal)


@router.post(
    "/v1/notifications/{notification_id}/read",
    status_code=204,
    responses=errors("NOT_FOUND"),
    summary="Mark one of my inbox messages as read",
)
async def mark_read(db: DbDep, clock: ClockDep, principal: PrincipalDep, notification_id: uuid.UUID) -> None:
    await service.mark_read(db, principal, notification_id, clock=clock)
