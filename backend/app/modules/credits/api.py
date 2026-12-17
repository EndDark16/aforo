from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from app.core.db import UnitOfWork
from app.core.http import errors, idempotent_response
from app.core.pagination import Page
from app.core.tenancy import ClientDep, ClockDep, DbDep, OwnerDep, PrincipalDep, StaffDep
from app.modules.credits import service
from app.modules.credits.schemas import (
    CreditsOut,
    LedgerEntryOut,
    PackageIn,
    PackageOut,
    PackagePatch,
    PurchaseIn,
    PurchaseOut,
)

router = APIRouter(tags=["credits"])


@router.get("/v1/packages", response_model=list[PackageOut], summary="List packages")
async def list_packages(db: DbDep, principal: PrincipalDep, include_inactive: bool = False) -> list[PackageOut]:
    return await service.list_packages(db, principal, include_inactive=include_inactive)


@router.post("/v1/packages", response_model=PackageOut, status_code=201, responses=errors("FORBIDDEN"))
async def create_package(db: DbDep, principal: OwnerDep, body: PackageIn) -> PackageOut:
    return await service.create_package(db, principal, body)


@router.get("/v1/packages/{package_id}", response_model=PackageOut, responses=errors("NOT_FOUND"))
async def get_package(db: DbDep, principal: PrincipalDep, package_id: uuid.UUID) -> PackageOut:
    return await service.get_package(db, principal, package_id)


@router.patch("/v1/packages/{package_id}", response_model=PackageOut, responses=errors("NOT_FOUND", "FORBIDDEN"))
async def patch_package(db: DbDep, principal: OwnerDep, package_id: uuid.UUID, body: PackagePatch) -> PackageOut:
    return await service.update_package(db, principal, package_id, body)


@router.delete(
    "/v1/packages/{package_id}",
    status_code=204,
    responses=errors("NOT_FOUND", "FORBIDDEN"),
    summary="Deactivate a package (kept for purchase history)",
)
async def delete_package(db: DbDep, principal: OwnerDep, package_id: uuid.UUID) -> Response:
    await service.deactivate_package(db, principal, package_id)
    return Response(status_code=204)


@router.post(
    "/v1/purchases",
    response_model=PurchaseOut,
    status_code=201,
    summary="Register a sale (idempotent)",
    responses=errors("NOT_FOUND", "FORBIDDEN", "IDEMPOTENCY_KEY_REQUIRED", "IDEMPOTENCY_KEY_REUSED"),
)
async def create_purchase(
    request: Request,
    db: DbDep,
    clock: ClockDep,
    principal: StaffDep,
    body: PurchaseIn,
    idempotency_key: Annotated[str | None, Header(description="UUID, one per sale intent")] = None,
) -> JSONResponse:
    async def handler(uow: UnitOfWork) -> tuple[int, dict[str, object]]:
        out = await service.purchase_in_uow(uow, principal, body, clock.now())
        return 201, out.model_dump(mode="json")

    return await idempotent_response(request, db, principal, body.model_dump(mode="json"), handler)


@router.get("/v1/purchases", response_model=Page[PurchaseOut], summary="Sales, newest first")
async def list_purchases(
    db: DbDep,
    principal: StaffDep,
    client_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> Page[PurchaseOut]:
    return await service.list_purchases(db, principal, client_id=client_id, cursor=cursor, limit=limit)


@router.get("/v1/me/credits", response_model=CreditsOut, summary="My credit lots")
async def my_credits(db: DbDep, clock: ClockDep, principal: ClientDep) -> CreditsOut:
    return await service.my_credits(db, principal, clock)


@router.get("/v1/me/ledger", response_model=Page[LedgerEntryOut], summary="My credit movements")
async def my_ledger(
    db: DbDep,
    principal: ClientDep,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> Page[LedgerEntryOut]:
    return await service.my_ledger(db, principal, cursor=cursor, limit=limit)
