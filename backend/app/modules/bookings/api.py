from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import JSONResponse

from app.core.db import UnitOfWork
from app.core.http import errors, idempotent_response
from app.core.pagination import Page
from app.core.tenancy import ClientDep, ClockDep, DbDep, OwnerDep, PrincipalDep, StaffDep
from app.modules.bookings import service
from app.modules.bookings.schemas import (
    BookingIn,
    BookingOut,
    CancelOut,
    MyBookingOut,
    MyBookingsOut,
    RosterOut,
    SessionCancelOut,
    SessionPatch,
)
from app.modules.catalog.schemas import SessionOut

router = APIRouter(tags=["bookings"])

_BOOK_ERRORS = errors(
    "SESSION_FULL",
    "NO_CREDITS",
    "ALREADY_BOOKED",
    "ALREADY_ON_WAITLIST",
    "BOOKING_WINDOW_CLOSED",
    "SESSION_NOT_BOOKABLE",
    "CLIENT_BLOCKED",
    "NOT_FOUND",
    "IDEMPOTENCY_KEY_REQUIRED",
    "IDEMPOTENCY_KEY_REUSED",
)


@router.post(
    "/v1/bookings",
    response_model=BookingOut,
    status_code=201,
    responses=_BOOK_ERRORS,
    summary="Book a class (idempotent; never oversells)",
)
async def create_booking(
    request: Request,
    db: DbDep,
    clock: ClockDep,
    principal: ClientDep,
    body: BookingIn,
    idempotency_key: Annotated[str | None, Header(description="UUID, one per booking intent")] = None,
) -> JSONResponse:
    async def handler(uow: UnitOfWork) -> tuple[int, dict[str, object]]:
        out = await service.book_in_uow(uow, principal, body.session_id, clock.now())
        return 201, out.model_dump(mode="json")

    return await idempotent_response(request, db, principal, body.model_dump(mode="json"), handler)


@router.get("/v1/bookings/me", response_model=MyBookingsOut, summary="My upcoming and past bookings")
async def my_bookings(db: DbDep, clock: ClockDep, principal: ClientDep) -> MyBookingsOut:
    return await service.my_bookings(db, principal, clock)


@router.get(
    "/v1/bookings/me/history",
    response_model=Page[MyBookingOut],
    summary="My past and cancelled bookings, most recent class first",
)
async def my_history(
    db: DbDep,
    clock: ClockDep,
    principal: ClientDep,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> Page[MyBookingOut]:
    return await service.my_history(db, principal, clock, cursor=cursor, limit=limit)


@router.get(
    "/v1/clients/{client_id}/bookings/history",
    response_model=Page[MyBookingOut],
    responses=errors("NOT_FOUND", "FORBIDDEN"),
    summary="A client's past and cancelled bookings (staff)",
)
async def client_history(
    db: DbDep,
    clock: ClockDep,
    principal: StaffDep,
    client_id: uuid.UUID,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> Page[MyBookingOut]:
    return await service.staff_client_history(db, principal, client_id, clock, cursor=cursor, limit=limit)


@router.post(
    "/v1/bookings/{booking_id}/cancel",
    response_model=CancelOut,
    responses=errors("NOT_FOUND", "INVALID_STATE_TRANSITION"),
    summary="Cancel a booking (on time refunds the credit; late does not)",
)
async def cancel_booking(db: DbDep, clock: ClockDep, principal: PrincipalDep, booking_id: uuid.UUID) -> CancelOut:
    return await service.cancel(db, principal, booking_id, clock)


@router.get("/v1/sessions", response_model=list[SessionOut], summary="Calendar between two instants")
async def list_sessions(
    db: DbDep,
    clock: ClockDep,
    principal: PrincipalDep,
    start: Annotated[datetime, Query(alias="from", description="ISO 8601 with timezone")],
    end: Annotated[datetime, Query(alias="to", description="ISO 8601 with timezone")],
) -> list[SessionOut]:
    return await service.calendar(db, principal, start=start, end=end, clock=clock)


@router.get("/v1/sessions/{session_id}", response_model=SessionOut, responses=errors("NOT_FOUND"))
async def get_session(db: DbDep, clock: ClockDep, principal: PrincipalDep, session_id: uuid.UUID) -> SessionOut:
    return await service.get_session(db, principal, session_id, clock)


@router.patch(
    "/v1/sessions/{session_id}",
    response_model=SessionOut,
    responses=errors("NOT_FOUND", "FORBIDDEN", "CONFLICT", "INVALID_STATE_TRANSITION"),
    summary="Edit capacity, coach, or time (time only without bookings)",
)
async def patch_session(
    db: DbDep, clock: ClockDep, principal: OwnerDep, session_id: uuid.UUID, body: SessionPatch
) -> SessionOut:
    return await service.update_session(db, principal, session_id, body, clock)


@router.post(
    "/v1/sessions/{session_id}/cancel",
    response_model=SessionCancelOut,
    responses=errors("NOT_FOUND", "FORBIDDEN", "INVALID_STATE_TRANSITION"),
    summary="Cancel a class: refunds everyone and notifies them",
)
async def cancel_session(db: DbDep, clock: ClockDep, principal: OwnerDep, session_id: uuid.UUID) -> SessionCancelOut:
    return await service.cancel_session(db, principal, session_id, clock)


@router.get("/v1/sessions/{session_id}/roster", response_model=RosterOut, responses=errors("NOT_FOUND", "FORBIDDEN"))
async def roster(db: DbDep, principal: StaffDep, session_id: uuid.UUID) -> RosterOut:
    return await service.roster(db, principal, session_id)
