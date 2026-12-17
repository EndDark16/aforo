from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

from app.core.db import UnitOfWork
from app.core.http import errors, idempotent_response
from app.core.tenancy import ClientDep, ClockDep, DbDep
from app.modules.bookings.schemas import BookingOut
from app.modules.waitlist import service
from app.modules.waitlist.schemas import MyWaitlistOut, WaitlistEntryOut

router = APIRouter(tags=["waitlist"])


@router.post(
    "/v1/sessions/{session_id}/waitlist",
    response_model=WaitlistEntryOut,
    status_code=201,
    responses=errors(
        "WAITLIST_NOT_ALLOWED",
        "ALREADY_ON_WAITLIST",
        "ALREADY_BOOKED",
        "BOOKING_WINDOW_CLOSED",
        "SESSION_NOT_BOOKABLE",
        "CLIENT_BLOCKED",
        "NOT_FOUND",
    ),
    summary="Join the waitlist of a full class",
)
async def join(db: DbDep, clock: ClockDep, principal: ClientDep, session_id: uuid.UUID) -> WaitlistEntryOut:
    return await service.join(db, principal, session_id, clock)


@router.delete(
    "/v1/sessions/{session_id}/waitlist",
    response_model=WaitlistEntryOut,
    responses=errors("NOT_FOUND"),
    summary="Leave the waitlist (an open offer passes to the next person)",
)
async def leave(db: DbDep, clock: ClockDep, principal: ClientDep, session_id: uuid.UUID) -> WaitlistEntryOut:
    return await service.leave(db, principal, session_id, clock)


@router.post(
    "/v1/waitlist/{entry_id}/accept",
    response_model=BookingOut,
    status_code=201,
    responses=errors(
        "OFFER_EXPIRED",
        "NO_CREDITS",
        "INVALID_STATE_TRANSITION",
        "BOOKING_WINDOW_CLOSED",
        "CLIENT_BLOCKED",
        "NOT_FOUND",
        "IDEMPOTENCY_KEY_REQUIRED",
        "IDEMPOTENCY_KEY_REUSED",
    ),
    summary="Accept a waitlist offer (idempotent)",
)
async def accept(
    request: Request,
    db: DbDep,
    clock: ClockDep,
    principal: ClientDep,
    entry_id: uuid.UUID,
    idempotency_key: Annotated[str | None, Header(description="UUID, one per accept intent")] = None,
) -> JSONResponse:
    async def handler(uow: UnitOfWork) -> tuple[int, dict[str, object]]:
        out = await service.accept_in_uow(uow, principal, entry_id, clock.now())
        return 201, out.model_dump(mode="json")

    return await idempotent_response(request, db, principal, {}, handler)


@router.post(
    "/v1/waitlist/{entry_id}/decline",
    response_model=WaitlistEntryOut,
    responses=errors("INVALID_STATE_TRANSITION", "NOT_FOUND"),
    summary="Decline an offer (same as leaving; the seat goes to the next person)",
)
async def decline(db: DbDep, clock: ClockDep, principal: ClientDep, entry_id: uuid.UUID) -> WaitlistEntryOut:
    return await service.decline(db, principal, entry_id, clock)


@router.get("/v1/waitlist/me", response_model=list[MyWaitlistOut], summary="My active waitlist entries")
async def my_waitlist(db: DbDep, clock: ClockDep, principal: ClientDep) -> list[MyWaitlistOut]:
    return await service.my_entries(db, principal, clock)
