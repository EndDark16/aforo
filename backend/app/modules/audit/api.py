from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.core.pagination import Page
from app.core.tenancy import DbDep, OwnerDep
from app.modules.audit import service
from app.modules.audit.schemas import AuditEntryOut

router = APIRouter(prefix="/v1/audit", tags=["audit"])


@router.get("", response_model=Page[AuditEntryOut], summary="Audit log (newest first)")
async def list_audit(
    db: DbDep,
    principal: OwnerDep,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
    entity: Annotated[str | None, Query(max_length=40)] = None,
) -> Page[AuditEntryOut]:
    return await service.list_entries(db, principal, cursor=cursor, limit=limit, entity=entity)
