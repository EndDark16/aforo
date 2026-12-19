from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.pagination import Page
from app.core.tenancy import DbDep, OwnerDep
from app.modules.audit import service
from app.modules.audit.schemas import AuditEntryOut, AuditKind, AuditPersonOut

router = APIRouter(prefix="/v1/audit", tags=["audit"])


@router.get("", response_model=Page[AuditEntryOut], summary="Audit log (newest first)")
async def list_audit(
    db: DbDep,
    principal: OwnerDep,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
    entity: Annotated[str | None, Query(max_length=40)] = None,
    kind: AuditKind | None = None,
    person_id: uuid.UUID | None = None,
) -> Page[AuditEntryOut]:
    return await service.list_entries(
        db, principal, cursor=cursor, limit=limit, entity=entity, kind=kind, person_id=person_id
    )


@router.get("/people", response_model=list[AuditPersonOut], summary="People who appear in the audit log")
async def audit_people(db: DbDep, principal: OwnerDep) -> list[AuditPersonOut]:
    return await service.people(db, principal)
