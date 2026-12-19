from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Cookie, Query, Request, Response
from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import AppError, problem_response
from app.core.http import errors
from app.core.pagination import Page
from app.core.security import REFRESH_TOKEN_TTL
from app.core.tenancy import ClockDep, DbDep, OwnerDep, PrincipalDep, SettingsDep, StaffDep
from app.modules.bookings import service as bookings
from app.modules.bookings.schemas import MyBookingsOut
from app.modules.credits import service as credits
from app.modules.credits.schemas import CreditsOut
from app.modules.identity import service
from app.modules.identity.schemas import (
    AuthSessionOut,
    ChangePasswordIn,
    ClientCreatedOut,
    ClientCreateIn,
    CoachCreatedOut,
    CoachCreateIn,
    CoachPatch,
    LoginIn,
    MeOut,
    PasswordResetOut,
    RegisterClientIn,
    RegisterStudioIn,
)
from app.modules.identity.service import IssuedSession
from app.modules.studios import service as studios
from app.modules.studios.schemas import MemberOut

router = APIRouter(tags=["identity"])

REFRESH_COOKIE = "aforo_refresh"
COOKIE_PATH = "/api/v1/auth"
# Readable companion of the httpOnly refresh cookie. It carries no secret, only tells the web
# app that a session may exist, so anonymous visitors never call /refresh (and never see a 401).
SESSION_HINT_COOKIE = "aforo_session"


def client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_proxy:
        forwarded = request.headers.get("x-forwarded-for", "")
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


def rate_limit_ip(request: Request, settings: Settings, bucket: str, clock_now: object) -> None:
    limiter = request.app.state.auth_limiter
    limiter.hit(f"{bucket}:{client_ip(request, settings)}", clock_now)


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)
    response.delete_cookie(SESSION_HINT_COOKIE, path="/")


def set_session_cookie(response: Response, issued: IssuedSession, settings: Settings) -> AuthSessionOut:
    response.set_cookie(
        REFRESH_COOKIE,
        issued.refresh_token,
        max_age=int(REFRESH_TOKEN_TTL.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=COOKIE_PATH,
    )
    response.set_cookie(
        SESSION_HINT_COOKIE,
        "1",
        max_age=int(REFRESH_TOKEN_TTL.total_seconds()),
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return issued.body


@router.post(
    "/v1/auth/register-studio",
    response_model=AuthSessionOut,
    status_code=201,
    responses=errors("EMAIL_TAKEN", "CONFLICT", "RATE_LIMITED"),
    summary="Create a studio and its owner",
)
async def register_studio(
    request: Request, response: Response, db: DbDep, clock: ClockDep, settings: SettingsDep, body: RegisterStudioIn
) -> AuthSessionOut:
    rate_limit_ip(request, settings, "register", clock.now())
    issued = await service.register_studio(db, body, secret=settings.jwt_secret, clock=clock)
    return set_session_cookie(response, issued, settings)


@router.post(
    "/v1/auth/register",
    response_model=AuthSessionOut,
    status_code=201,
    responses=errors("EMAIL_TAKEN", "NOT_FOUND", "RATE_LIMITED"),
    summary="Register as a client of a studio (or join it with an existing account)",
)
async def register_client(
    request: Request, response: Response, db: DbDep, clock: ClockDep, settings: SettingsDep, body: RegisterClientIn
) -> AuthSessionOut:
    rate_limit_ip(request, settings, "register", clock.now())
    issued = await service.register_client(db, body, secret=settings.jwt_secret, clock=clock)
    return set_session_cookie(response, issued, settings)


@router.post(
    "/v1/auth/login",
    response_model=AuthSessionOut,
    responses=errors("INVALID_CREDENTIALS", "ACCOUNT_LOCKED", "RATE_LIMITED"),
    summary="Sign in to a studio",
)
async def login(
    request: Request, response: Response, db: DbDep, clock: ClockDep, settings: SettingsDep, body: LoginIn
) -> AuthSessionOut:
    rate_limit_ip(request, settings, "login", clock.now())
    issued = await service.login(
        db, body, secret=settings.jwt_secret, clock=clock, lockout=request.app.state.login_lockout
    )
    return set_session_cookie(response, issued, settings)


@router.post(
    "/v1/auth/refresh",
    response_model=AuthSessionOut,
    responses=errors("RATE_LIMITED"),
    summary="Rotate the refresh cookie and get a new access token",
)
async def refresh(
    request: Request,
    response: Response,
    db: DbDep,
    clock: ClockDep,
    settings: SettingsDep,
    aforo_refresh: Annotated[str | None, Cookie()] = None,
) -> AuthSessionOut | Response:
    rate_limit_ip(request, settings, "refresh", clock.now())
    try:
        issued = await service.refresh(db, aforo_refresh, secret=settings.jwt_secret, clock=clock)
    except AppError as error:
        # Headers set on the injected `response` are dropped when an exception handler renders the
        # error, so the rejection is rendered here to make the browser forget both cookies.
        rejected = problem_response(error)
        clear_session_cookies(rejected)
        return rejected
    return set_session_cookie(response, issued, settings)


@router.post("/v1/auth/logout", status_code=204, summary="Revoke the session and clear the cookie")
async def logout(db: DbDep, clock: ClockDep, aforo_refresh: Annotated[str | None, Cookie()] = None) -> Response:
    await service.logout(db, aforo_refresh, clock=clock)
    out = Response(status_code=204)
    clear_session_cookies(out)
    return out


@router.post("/v1/auth/change-password", response_model=AuthSessionOut, responses=errors("INVALID_CREDENTIALS"))
async def change_password(
    response: Response,
    db: DbDep,
    clock: ClockDep,
    settings: SettingsDep,
    principal: PrincipalDep,
    body: ChangePasswordIn,
) -> AuthSessionOut:
    issued = await service.change_password(db, principal, body, secret=settings.jwt_secret, clock=clock)
    return set_session_cookie(response, issued, settings)


@router.get("/v1/me", response_model=MeOut, summary="Profile, studio, role, live balance and block")
async def me(db: DbDep, clock: ClockDep, principal: PrincipalDep) -> MeOut:
    return await service.me(db, principal, clock=clock)


# ---------------------------------------------------------------- coaches


@router.get("/v1/coaches", response_model=Page[MemberOut], responses=errors("FORBIDDEN"))
async def list_coaches(
    db: DbDep,
    principal: OwnerDep,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> Page[MemberOut]:
    return await service.list_coaches(db, principal, cursor=cursor, limit=limit)


@router.post(
    "/v1/coaches",
    response_model=CoachCreatedOut,
    status_code=201,
    responses=errors("EMAIL_TAKEN", "FORBIDDEN"),
    summary="Create a coach with a temporary password (shown once)",
)
async def create_coach(db: DbDep, principal: OwnerDep, body: CoachCreateIn) -> CoachCreatedOut:
    return await service.create_coach(db, principal, body)


@router.patch("/v1/coaches/{coach_id}", response_model=MemberOut, responses=errors("NOT_FOUND", "FORBIDDEN"))
async def patch_coach(db: DbDep, principal: OwnerDep, coach_id: uuid.UUID, body: CoachPatch) -> MemberOut:
    return await service.update_coach(db, principal, coach_id, body)


# ---------------------------------------------------------------- clients


class ClientDetailOut(BaseModel):
    client: MemberOut
    credits: CreditsOut
    bookings: MyBookingsOut
    no_shows_in_window: int


@router.get("/v1/clients", response_model=Page[MemberOut], responses=errors("FORBIDDEN"))
async def list_clients(
    db: DbDep,
    clock: ClockDep,
    principal: StaffDep,
    q: Annotated[str | None, Query(max_length=80, description="Name, email or phone")] = None,
    cursor: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> Page[MemberOut]:
    async with db.tenant(principal.studio_id) as uow:
        return await studios.list_member_profiles(
            uow, role="client", search=q, cursor=cursor, limit=limit, now=clock.now()
        )


@router.post(
    "/v1/clients",
    response_model=ClientCreatedOut,
    status_code=201,
    responses=errors("FORBIDDEN", "EMAIL_TAKEN", "VALIDATION_ERROR"),
    summary="Sign up a client at the front desk (staff)",
)
async def create_client(db: DbDep, clock: ClockDep, principal: StaffDep, data: ClientCreateIn) -> ClientCreatedOut:
    return await service.create_client(db, principal, data, clock=clock)


@router.get("/v1/clients/{client_id}", response_model=ClientDetailOut, responses=errors("NOT_FOUND", "FORBIDDEN"))
async def get_client(db: DbDep, clock: ClockDep, principal: StaffDep, client_id: uuid.UUID) -> ClientDetailOut:
    from app.core.errors import not_found
    from app.modules.attendance.domain import no_show_window_start

    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        profile = await studios.member_profile(uow, client_id, "client")
        if profile is None:
            raise not_found("Client")
        ctx = await studios.current(uow)
        return ClientDetailOut(
            client=profile,
            credits=await credits.client_credits(uow, client_id, now),
            bookings=await bookings.client_bookings(uow, client_id, now),
            no_shows_in_window=await bookings.count_no_shows_since(
                uow, client_id, no_show_window_start(now, ctx.policies)
            ),
        )


@router.post(
    "/v1/members/{user_id}/reset-password",
    response_model=PasswordResetOut,
    responses=errors("NOT_FOUND", "FORBIDDEN", "CONFLICT"),
    summary="Give a client or coach a temporary password (owner only)",
)
async def reset_member_password(
    db: DbDep, principal: OwnerDep, clock: ClockDep, user_id: uuid.UUID
) -> PasswordResetOut:
    return await service.reset_password(db, principal, user_id, clock=clock)
