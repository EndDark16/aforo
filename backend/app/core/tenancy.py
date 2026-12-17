"""FastAPI dependencies: database, clock, authenticated principal and role checks."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request

from app.core.clock import Clock
from app.core.config import Settings
from app.core.db import Database
from app.core.errors import AppError
from app.core.security import Principal, Role, decode_access_token

# Endpoints reachable while a password change is pending.
_PASSWORD_CHANGE_ALLOWED = {"/v1/auth/change-password", "/v1/auth/logout", "/v1/me"}


def get_db(request: Request) -> Database:
    db: Database = request.app.state.db
    return db


def get_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


DbDep = Annotated[Database, Depends(get_db)]
ClockDep = Annotated[Clock, Depends(get_clock)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def get_principal(request: Request, clock: ClockDep, settings: SettingsDep) -> Principal:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise AppError("UNAUTHENTICATED", "Missing bearer token")
    principal = decode_access_token(token, settings.jwt_secret, clock.now())
    if principal.must_change_password and request.url.path not in _PASSWORD_CHANGE_ALLOWED:
        raise AppError("FORBIDDEN", "Password change required", extra={"password_change_required": True})
    request.state.principal = principal
    return principal


PrincipalDep = Annotated[Principal, Depends(get_principal)]


def require_role(*roles: Role) -> Callable[..., Awaitable[Principal]]:
    async def dependency(principal: PrincipalDep) -> Principal:
        if principal.role not in roles:
            raise AppError("FORBIDDEN", "Your role cannot perform this action")
        return principal

    return dependency


OwnerDep = Annotated[Principal, Depends(require_role("owner"))]
StaffDep = Annotated[Principal, Depends(require_role("owner", "coach"))]
ClientDep = Annotated[Principal, Depends(require_role("client"))]
