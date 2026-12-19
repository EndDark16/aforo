from __future__ import annotations

import uuid

from fastapi import APIRouter, Response

from app.core.http import errors
from app.core.tenancy import ClockDep, DbDep, OwnerDep, PrincipalDep
from app.modules.catalog import service
from app.modules.catalog.schemas import (
    ClassTypeIn,
    ClassTypeOut,
    ClassTypePatch,
    GenerateIn,
    GenerateOut,
    TemplateIn,
    TemplateOut,
    TemplatePatch,
)

router = APIRouter(tags=["catalog"])


@router.get("/v1/class-types", response_model=list[ClassTypeOut], summary="List class types")
async def list_types(db: DbDep, principal: PrincipalDep, include_inactive: bool = False) -> list[ClassTypeOut]:
    return await service.list_types(db, principal, include_inactive=include_inactive)


@router.post("/v1/class-types", response_model=ClassTypeOut, status_code=201, responses=errors("FORBIDDEN"))
async def create_type(db: DbDep, principal: OwnerDep, body: ClassTypeIn) -> ClassTypeOut:
    return await service.create_type(db, principal, body)


@router.get("/v1/class-types/{type_id}", response_model=ClassTypeOut, responses=errors("NOT_FOUND"))
async def get_type(db: DbDep, principal: PrincipalDep, type_id: uuid.UUID) -> ClassTypeOut:
    return await service.get_type(db, principal, type_id)


@router.patch("/v1/class-types/{type_id}", response_model=ClassTypeOut, responses=errors("NOT_FOUND", "FORBIDDEN"))
async def patch_type(db: DbDep, principal: OwnerDep, type_id: uuid.UUID, body: ClassTypePatch) -> ClassTypeOut:
    return await service.update_type(db, principal, type_id, body)


@router.delete(
    "/v1/class-types/{type_id}",
    status_code=204,
    responses=errors("NOT_FOUND", "FORBIDDEN"),
    summary="Deactivate a class type",
)
async def delete_type(db: DbDep, principal: OwnerDep, type_id: uuid.UUID) -> Response:
    await service.deactivate_type(db, principal, type_id)
    return Response(status_code=204)


@router.get("/v1/schedule-templates", response_model=list[TemplateOut], responses=errors("FORBIDDEN"))
async def list_templates(db: DbDep, principal: OwnerDep) -> list[TemplateOut]:
    return await service.list_templates(db, principal)


@router.post(
    "/v1/schedule-templates", response_model=TemplateOut, status_code=201, responses=errors("NOT_FOUND", "FORBIDDEN")
)
async def create_template(db: DbDep, principal: OwnerDep, body: TemplateIn) -> TemplateOut:
    return await service.create_template(db, principal, body)


@router.get(
    "/v1/schedule-templates/{template_id}", response_model=TemplateOut, responses=errors("NOT_FOUND", "FORBIDDEN")
)
async def get_template(db: DbDep, principal: OwnerDep, template_id: uuid.UUID) -> TemplateOut:
    return await service.get_template(db, principal, template_id)


@router.patch(
    "/v1/schedule-templates/{template_id}", response_model=TemplateOut, responses=errors("NOT_FOUND", "FORBIDDEN")
)
async def patch_template(db: DbDep, principal: OwnerDep, template_id: uuid.UUID, body: TemplatePatch) -> TemplateOut:
    return await service.update_template(db, principal, template_id, body)


@router.delete(
    "/v1/schedule-templates/{template_id}",
    status_code=204,
    responses=errors("NOT_FOUND", "FORBIDDEN"),
    summary="Deactivate a template (existing sessions are kept)",
)
async def delete_template(db: DbDep, principal: OwnerDep, template_id: uuid.UUID) -> Response:
    await service.deactivate_template(db, principal, template_id)
    return Response(status_code=204)


@router.post(
    "/v1/schedule/generate",
    response_model=GenerateOut,
    responses=errors("FORBIDDEN"),
    summary="Create sessions from active templates (idempotent)",
)
async def generate(db: DbDep, clock: ClockDep, principal: OwnerDep, body: GenerateIn) -> GenerateOut:
    return await service.generate(db, principal, body.weeks, clock, dry_run=body.dry_run)
