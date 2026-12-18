"""Scheduled sweep catalogue and secret checking."""

from __future__ import annotations

import hmac
from datetime import timedelta
from enum import StrEnum

from app.core.errors import AppError, not_found


class JobName(StrEnum):
    EXPIRE_OFFERS = "expire-offers"
    CLOSE_SESSIONS = "close-sessions"
    EXPIRE_CREDITS = "expire-credits"
    CREDIT_EXPIRY_REMINDERS = "credit-expiry-reminders"
    PURGE_IDEMPOTENCY = "purge-idempotency"
    RESET_DEMO = "reset-demo"
    PURGE_E2E_SMOKE = "purge-e2e-smoke"


# Throwaway tenant used by the production end-to-end run; it never shares data with the demo.
E2E_SMOKE_SLUG = "e2e-smoke"


IDEMPOTENCY_TTL = timedelta(hours=24)


def parse_job(name: str) -> JobName:
    try:
        return JobName(name)
    except ValueError as exc:
        raise not_found("Job") from exc


def check_secret(provided: str | None, expected: str) -> None:
    if not provided or not hmac.compare_digest(provided.encode(), expected.encode()):
        raise AppError("UNAUTHENTICATED", "Invalid jobs secret")
