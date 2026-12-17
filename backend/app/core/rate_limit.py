"""In-memory rate limiting and login lockout (single API instance by design)."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.core.errors import AppError


@dataclass
class SlidingWindowLimiter:
    """Allow at most ``limit`` hits per ``window`` for each key."""

    limit: int
    window: timedelta
    _hits: dict[str, deque[datetime]] = field(default_factory=lambda: defaultdict(deque))

    def hit(self, key: str, now: datetime) -> None:
        bucket = self._hits[key]
        cutoff = now - self.window
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.limit:
            retry_after = int((bucket[0] + self.window - now).total_seconds()) + 1
            raise AppError(
                "RATE_LIMITED",
                "Too many requests, try again later",
                extra={"retry_after": retry_after},
            )
        bucket.append(now)

    def reset(self) -> None:
        self._hits.clear()


@dataclass
class LoginLockout:
    """Lock an (email, studio) pair after ``max_failures`` consecutive failures."""

    max_failures: int = 5
    lock_for: timedelta = timedelta(minutes=15)
    _failures: dict[str, int] = field(default_factory=dict)
    _locked_until: dict[str, datetime] = field(default_factory=dict)

    @staticmethod
    def key(studio_slug: str, email: str) -> str:
        return f"{studio_slug.lower()}|{email.lower()}"

    def check(self, key: str, now: datetime) -> None:
        until = self._locked_until.get(key)
        if until is not None:
            if until > now:
                raise AppError(
                    "ACCOUNT_LOCKED",
                    "Too many failed attempts. Try again in a few minutes.",
                    extra={"locked_until": until.isoformat()},
                )
            del self._locked_until[key]
            self._failures.pop(key, None)

    def failure(self, key: str, now: datetime) -> None:
        count = self._failures.get(key, 0) + 1
        self._failures[key] = count
        if count >= self.max_failures:
            self._locked_until[key] = now + self.lock_for
            self._failures[key] = 0

    def success(self, key: str) -> None:
        self._failures.pop(key, None)
        self._locked_until.pop(key, None)

    def reset(self) -> None:
        self._failures.clear()
        self._locked_until.clear()
