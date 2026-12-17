"""Shared HTTP helpers: idempotent POST execution and OpenAPI error documentation."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.db import Database
from app.core.errors import PROBLEM_JSON, status_for
from app.core.idempotency import Handler, parse_key, run_idempotent
from app.core.security import Principal


async def idempotent_response(
    request: Request, db: Database, principal: Principal, body: Any, handler: Handler
) -> JSONResponse:
    key = parse_key(request.headers.get("idempotency-key"))
    status, payload = await run_idempotent(
        db,
        studio_id=principal.studio_id,
        user_id=principal.user_id,
        key=key,
        method=request.method,
        path=request.url.path,
        body=body,
        handler=handler,
    )
    media_type = PROBLEM_JSON if status >= 400 else "application/json"
    return JSONResponse(status_code=status, content=payload, media_type=media_type)


_EXAMPLE = {
    "type": "https://aforo.app/problems/session-full",
    "title": "Session is full",
    "status": 409,
    "detail": "This session is full",
    "code": "SESSION_FULL",
}


def errors(*codes: str) -> dict[int | str, dict[str, Any]]:
    """OpenAPI ``responses`` entry listing the problem codes an endpoint can return."""
    by_status: dict[int, list[str]] = {}
    for code in (*codes, "UNAUTHENTICATED", "VALIDATION_ERROR"):
        by_status.setdefault(status_for(code), []).append(code)
    out: dict[int | str, dict[str, Any]] = {}
    for status, status_codes in sorted(by_status.items()):
        unique = sorted(set(status_codes))
        out[status] = {
            "description": "Problem details. Possible codes: " + ", ".join(unique),
            "content": {PROBLEM_JSON: {"example": {**_EXAMPLE, "status": status, "code": unique[0]}}},
        }
    return out
