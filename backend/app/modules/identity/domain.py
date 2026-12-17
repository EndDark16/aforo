"""Pure identity rules: email normalisation, password policy and refresh rotation."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from app.core.errors import AppError
from app.core.security import MIN_PASSWORD_LENGTH

MAX_PASSWORD_LENGTH = 128


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AppError(
            "VALIDATION_ERROR",
            f"Password must have at least {MIN_PASSWORD_LENGTH} characters",
            errors=[{"loc": ["body", "password"], "msg": "too short", "type": "password_policy"}],
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise AppError(
            "VALIDATION_ERROR",
            f"Password must have at most {MAX_PASSWORD_LENGTH} characters",
            errors=[{"loc": ["body", "password"], "msg": "too long", "type": "password_policy"}],
        )


class RefreshOutcome(StrEnum):
    ROTATE = "rotate"
    REUSE_DETECTED = "reuse_detected"
    EXPIRED = "expired"


def refresh_outcome(*, revoked_at: datetime | None, expires_at: datetime, now: datetime) -> RefreshOutcome:
    """A rotated (revoked) token presented again means it was stolen: revoke the family."""
    if revoked_at is not None:
        return RefreshOutcome.REUSE_DETECTED
    if expires_at <= now:
        return RefreshOutcome.EXPIRED
    return RefreshOutcome.ROTATE
