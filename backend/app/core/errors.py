"""Application errors rendered as RFC 9457 problem details."""

from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse

PROBLEM_JSON = "application/problem+json"

_TITLES: dict[str, str] = {
    "VALIDATION_ERROR": "Validation error",
    "UNAUTHENTICATED": "Authentication required",
    "FORBIDDEN": "Forbidden",
    "NOT_FOUND": "Not found",
    "RATE_LIMITED": "Too many requests",
    "EMAIL_TAKEN": "Email already registered",
    "INVALID_CREDENTIALS": "Invalid credentials",
    "ACCOUNT_LOCKED": "Account temporarily locked",
    "SESSION_FULL": "Session is full",
    "NO_CREDITS": "No credits available",
    "ALREADY_BOOKED": "Already booked",
    "BOOKING_WINDOW_CLOSED": "Booking window closed",
    "SESSION_NOT_BOOKABLE": "Session not bookable",
    "CLIENT_BLOCKED": "Client blocked",
    "ALREADY_ON_WAITLIST": "Already on waitlist",
    "WAITLIST_NOT_ALLOWED": "Waitlist not allowed",
    "OFFER_EXPIRED": "Offer expired",
    "INVALID_STATE_TRANSITION": "Invalid state transition",
    "IDEMPOTENCY_KEY_REQUIRED": "Idempotency-Key header required",
    "IDEMPOTENCY_KEY_REUSED": "Idempotency-Key reused with a different request",
    "CONFLICT": "Conflict",
    "INTERNAL_ERROR": "Internal server error",
}

_STATUS: dict[str, int] = {
    "VALIDATION_ERROR": 422,
    "UNAUTHENTICATED": 401,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "RATE_LIMITED": 429,
    "EMAIL_TAKEN": 409,
    "INVALID_CREDENTIALS": 401,
    "ACCOUNT_LOCKED": 423,
    "SESSION_FULL": 409,
    "NO_CREDITS": 409,
    "ALREADY_BOOKED": 409,
    "BOOKING_WINDOW_CLOSED": 409,
    "SESSION_NOT_BOOKABLE": 409,
    "CLIENT_BLOCKED": 403,
    "ALREADY_ON_WAITLIST": 409,
    "WAITLIST_NOT_ALLOWED": 409,
    "OFFER_EXPIRED": 409,
    "INVALID_STATE_TRANSITION": 409,
    "IDEMPOTENCY_KEY_REQUIRED": 400,
    "IDEMPOTENCY_KEY_REUSED": 422,
    "CONFLICT": 409,
    "INTERNAL_ERROR": 500,
}

ERROR_CODES: tuple[str, ...] = tuple(_STATUS)


class AppError(Exception):
    """A business or protocol error with a stable machine-readable code."""

    def __init__(
        self,
        code: str,
        detail: str | None = None,
        *,
        status: int | None = None,
        extra: dict[str, Any] | None = None,
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        if code not in _STATUS:
            raise ValueError(f"unknown error code {code}")
        self.code = code
        self.status = status or _STATUS[code]
        self.title = _TITLES[code]
        self.detail = detail or self.title
        self.extra = extra or {}
        self.errors = errors
        super().__init__(f"{code}: {self.detail}")

    def to_problem(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "type": f"https://aforo.app/problems/{self.code.lower().replace('_', '-')}",
            "title": self.title,
            "status": self.status,
            "detail": self.detail,
            "code": self.code,
        }
        if self.errors is not None:
            body["errors"] = self.errors
        body.update(self.extra)
        return body


def not_found(entity: str = "Resource") -> AppError:
    return AppError("NOT_FOUND", f"{entity} not found")


def status_for(code: str) -> int:
    return _STATUS[code]


def problem_response(error: AppError, request_id: str | None = None) -> JSONResponse:
    """Render an error as an RFC 9457 response (the request id is only shown for 5xx)."""
    body = error.to_problem()
    if request_id and error.status >= 500:
        body["request_id"] = request_id
    headers = {}
    if error.code == "RATE_LIMITED" and "retry_after" in error.extra:
        headers["Retry-After"] = str(error.extra["retry_after"])
    return JSONResponse(status_code=error.status, content=body, media_type=PROBLEM_JSON, headers=headers)
