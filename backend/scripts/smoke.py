"""End-to-end smoke test against a running deployment (local, CI or production).

Usage: python -m scripts.smoke https://api.example.com
Exercises: health, readiness, demo login, calendar, booking, cancellation and the inbox.
Exit code 0 means the main flow works end to end.
"""

from __future__ import annotations

import sys
import uuid
from datetime import UTC, datetime, timedelta

import httpx


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")
    print(f"ok   {message}")


def main(argv: list[str]) -> int:
    base = argv[1].rstrip("/") if len(argv) > 1 else "http://localhost:8000"
    with httpx.Client(base_url=base, timeout=30) as http:
        health = http.get("/health").json()
        check(health.get("status") == "ok", f"health (commit {health.get('commit')})")
        check(http.get("/ready").status_code == 200, "ready (database reachable)")
        check(http.get("/docs").status_code == 200, "interactive API docs")
        login = http.post("/v1/demo/login", json={"role": "client"})
        check(login.status_code == 200, "demo login as client")
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        now = datetime.now(UTC)
        sessions = http.get(
            "/v1/sessions",
            headers=headers,
            params={"from": (now + timedelta(hours=7)).isoformat(), "to": (now + timedelta(days=6)).isoformat()},
        ).json()
        check(isinstance(sessions, list) and len(sessions) > 0, "calendar lists upcoming classes")
        target = next((s for s in sessions if s["spots_left"] > 0 and not s["my_booking_status"]), None)
        check(target is not None, "a class with free spots exists")
        assert target is not None
        booked = http.post(
            "/v1/bookings",
            headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
            json={"session_id": target["id"]},
        )
        check(booked.status_code == 201, f"booking created ({booked.status_code})")
        cancelled = http.post(f"/v1/bookings/{booked.json()['id']}/cancel", headers=headers)
        check(cancelled.status_code == 200 and cancelled.json()["credit_refunded"], "on-time cancel refunds the credit")
        check(http.get("/v1/notifications/me", headers=headers).status_code == 200, "inbox reachable")
        owner = http.post("/v1/demo/login", json={"role": "owner"})
        owner_headers = {"Authorization": f"Bearer {owner.json()['access_token']}"}
        check(http.get("/v1/reports/summary", headers=owner_headers).status_code == 200, "owner dashboard")
    print("Smoke test passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
