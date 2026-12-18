"""FastAPI application factory."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.clock import Clock, SystemClock
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.errors import PROBLEM_JSON, AppError
from app.core.logging import configure_logging, get_logger
from app.core.outbox import OutboxDispatcher
from app.core.rate_limit import LoginLockout, SlidingWindowLimiter
from app.modules.attendance.api import router as attendance_router
from app.modules.audit.api import router as audit_router
from app.modules.bookings.api import router as bookings_router
from app.modules.catalog.api import router as catalog_router
from app.modules.credits.api import router as credits_router
from app.modules.demo import service as demo_service
from app.modules.demo.api import router as demo_router
from app.modules.identity.api import router as identity_router
from app.modules.jobs.api import router as jobs_router
from app.modules.notifications.api import router as notifications_router
from app.modules.notifications.email import sender_from_settings
from app.modules.notifications.service import make_handler
from app.modules.reports.api import router as reports_router
from app.modules.studios.api import router as studios_router
from app.modules.waitlist.api import router as waitlist_router

log = get_logger("app")

DESCRIPTION = """
Aforo is a multi-tenant booking API for boutique fitness studios.

* Errors use RFC 9457 `application/problem+json` with a stable `code`.
* `POST /v1/bookings`, `POST /v1/purchases` and `POST /v1/waitlist/{id}/accept` require an
  `Idempotency-Key` header (UUID).
* Authenticate with `Authorization: Bearer <access token>`; the refresh token travels in an
  HttpOnly cookie through the web app's proxy.
"""


def _problem(error: AppError, request_id: str | None = None) -> JSONResponse:
    body = error.to_problem()
    if request_id and error.status >= 500:
        body["request_id"] = request_id
    headers = {}
    if error.code == "RATE_LIMITED" and "retry_after" in error.extra:
        headers["Retry-After"] = str(error.extra["retry_after"])
    return JSONResponse(status_code=error.status, content=body, media_type=PROBLEM_JSON, headers=headers)


def _install_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> JSONResponse:
        return _problem(exc, getattr(request.state, "request_id", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"loc": list(e.get("loc", ())), "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))}
            for e in exc.errors()
        ]
        return _problem(AppError("VALIDATION_ERROR", "The request is not valid", errors=details))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return _problem(AppError("NOT_FOUND", "Route not found"))
        if exc.status_code == 405:
            return _problem(AppError("NOT_FOUND", "Method not allowed", status=405))
        return _problem(AppError("CONFLICT", str(exc.detail), status=exc.status_code))

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        log.exception("request.unhandled_error", request_id=request_id)
        return _problem(
            AppError("INTERNAL_ERROR", "Something went wrong. Share the request id with support."), request_id
        )


_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
}


def _install_middleware(app: FastAPI, settings: Settings) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        incoming = request.headers.get("x-request-id", "")
        request_id = incoming if 8 <= len(incoming) <= 64 and incoming.replace("-", "").isalnum() else uuid.uuid4().hex
        request.state.request_id = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        response = await call_next(request)
        principal = getattr(request.state, "principal", None)
        log.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            studio_id=str(principal.studio_id) if principal else None,
            user_id=str(principal.user_id) if principal else None,
        )
        response.headers["X-Request-ID"] = request_id
        for key, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )


def create_app(
    settings: Settings | None = None,
    *,
    clock: Clock | None = None,
    db: Database | None = None,
    start_dispatcher: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    clock = clock or SystemClock()
    configure_logging(settings.log_level, json_output=settings.env != "local")
    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.env, traces_sample_rate=0.0)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database: Database = app.state.db
        dispatcher: OutboxDispatcher = app.state.dispatcher
        if start_dispatcher:
            dispatcher.start()
        try:
            yield
        finally:
            await dispatcher.stop()
            if db is None:
                await database.dispose()

    app = FastAPI(
        title="Aforo API",
        version="0.1.0",
        description=DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    database = db or Database.from_settings(settings)
    app.state.settings = settings
    app.state.clock = clock
    app.state.db = database
    app.state.auth_limiter = SlidingWindowLimiter(
        limit=settings.auth_rate_limit_per_minute, window=timedelta(minutes=1)
    )
    app.state.login_lockout = LoginLockout()
    app.state.dispatcher = OutboxDispatcher(
        database, clock, make_handler(sender_from_settings(settings), clock), poll_seconds=settings.outbox_poll_seconds
    )

    async def demo_reset() -> int:
        return await demo_service.reset(database, clock=clock, secret=settings.jwt_secret)

    app.state.demo_reset = demo_reset

    _install_handlers(app)
    _install_middleware(app, settings)

    for router in (
        identity_router,
        studios_router,
        catalog_router,
        credits_router,
        bookings_router,
        waitlist_router,
        attendance_router,
        reports_router,
        notifications_router,
        audit_router,
        demo_router,
        jobs_router,
    ):
        app.include_router(router)

    @app.get("/health", tags=["ops"], summary="Liveness")
    async def health() -> dict[str, str]:
        return {"status": "ok", "commit": settings.git_commit}

    @app.get("/ready", tags=["ops"], summary="Readiness: database reachable")
    async def ready() -> Any:
        try:
            async with database.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001 - any connection failure means not ready
            log.warning("ready.database_unreachable")
            return JSONResponse(status_code=503, content={"status": "unavailable"})
        return {"status": "ready"}

    return app


def app_factory() -> FastAPI:
    """Entry point for ``uvicorn --factory app.main:app_factory``."""
    return create_app()
