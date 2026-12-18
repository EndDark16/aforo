from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app.core.errors import not_found
from app.core.http import errors
from app.core.tenancy import ClockDep, DbDep, SettingsDep
from app.modules.demo import service
from app.modules.demo.schemas import DemoLoginIn
from app.modules.identity.api import rate_limit_ip, set_session_cookie
from app.modules.identity.schemas import AuthSessionOut

router = APIRouter(tags=["demo"])


@router.post(
    "/v1/demo/login",
    response_model=AuthSessionOut,
    responses=errors("NOT_FOUND", "RATE_LIMITED"),
    summary="One-click sign-in as a demo client, coach or owner (DEMO_MODE only)",
)
async def demo_login(
    request: Request, response: Response, db: DbDep, clock: ClockDep, settings: SettingsDep, body: DemoLoginIn
) -> AuthSessionOut:
    if not settings.demo_mode:
        raise not_found("Demo")
    rate_limit_ip(request, settings, "demo", clock.now())
    issued = await service.login(db, body.role, secret=settings.jwt_secret, clock=clock)
    return set_session_cookie(response, issued, settings)
