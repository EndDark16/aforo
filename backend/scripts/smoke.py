"""End-to-end smoke test against a running deployment (local, CI or production).

Usage: JOBS_SECRET=... python -m scripts.smoke https://api.example.com

It never touches the public demo. It creates the throwaway studio ``e2e-smoke`` (owner, class,
package, client), books and cancels a class, checks the inbox and the owner dashboard, wipes the
studio again and finally proves that nobody's activity reached ``pulso-demo`` meanwhile.
Without JOBS_SECRET only health, readiness and the API docs are checked.
Exit code 0 means the main flow works end to end.
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

SLUG = "e2e-smoke"
PASSWORD = "una-clave-segura-1"  # noqa: S105 - throwaway account, deleted at the end of the run
TZ = ZoneInfo("America/Bogota")


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")
    print(f"ok   {message}")


def expect(response: httpx.Response, status: int, message: str) -> Any:
    check(response.status_code == status, f"{message} ({response.status_code})")
    return response.json() if response.content else {}


def purge(http: httpx.Client, jobs: dict[str, str]) -> None:
    expect(http.post("/internal/jobs/purge-e2e-smoke", headers=jobs), 200, "e2e-smoke studio wiped")


def flow(http: httpx.Client, jobs: dict[str, str]) -> None:
    run = uuid.uuid4().hex[:8]
    owner = expect(
        http.post(
            "/v1/auth/register-studio",
            json={
                "studio_name": "E2E Smoke",
                "studio_slug": SLUG,
                "owner": {"full_name": "Dueña Smoke", "email": f"smoke.owner.{run}@example.com", "password": PASSWORD},
            },
        ),
        201,
        "e2e-smoke studio created",
    )
    staff = {"Authorization": f"Bearer {owner['access_token']}"}
    kind = expect(
        http.post(
            "/v1/class-types", headers=staff, json={"name": "Funcional", "default_capacity": 8, "duration_min": 50}
        ),
        201,
        "class type created",
    )
    package = expect(
        http.post(
            "/v1/packages",
            headers=staff,
            json={"name": "4 clases", "credits": 4, "validity_days": 30, "price_cop": 80_000},
        ),
        201,
        "package created",
    )
    tomorrow = (datetime.now(TZ) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    expect(
        http.post(
            "/v1/schedule-templates",
            headers=staff,
            json={"class_type_id": kind["id"], "weekday": tomorrow.weekday(), "start_time": "10:00"},
        ),
        201,
        "schedule template created",
    )
    expect(http.post("/v1/schedule/generate", headers=staff, json={"weeks": 1}), 200, "classes generated")
    client = expect(
        http.post(
            "/v1/auth/register",
            json={
                "studio_slug": SLUG,
                "full_name": "Cliente Smoke",
                "email": f"smoke.client.{run}@example.com",
                "password": PASSWORD,
                "accept_privacy": True,
            },
        ),
        201,
        "client registered",
    )
    expect(
        http.post(
            "/v1/purchases",
            headers={**staff, "Idempotency-Key": str(uuid.uuid4())},
            json={"client_id": client["user"]["id"], "package_id": package["id"], "method": "cash"},
        ),
        201,
        "package sold",
    )
    headers = {"Authorization": f"Bearer {client['access_token']}"}
    sessions = expect(
        http.get(
            "/v1/sessions",
            headers=headers,
            params={
                "from": (tomorrow - timedelta(hours=1)).isoformat(),
                "to": (tomorrow + timedelta(hours=1)).isoformat(),
            },
        ),
        200,
        "calendar reachable",
    )
    check(isinstance(sessions, list) and len(sessions) == 1, "tomorrow's class is listed")
    booked = expect(
        http.post(
            "/v1/bookings",
            headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
            json={"session_id": sessions[0]["id"]},
        ),
        201,
        "booking created",
    )
    cancelled = expect(http.post(f"/v1/bookings/{booked['id']}/cancel", headers=headers), 200, "booking cancelled")
    check(bool(cancelled.get("credit_refunded")), "on-time cancel refunds the credit")
    expect(http.get("/v1/notifications/me", headers=headers), 200, "inbox reachable")
    expect(http.get("/v1/reports/summary", headers=staff), 200, "owner dashboard")


def main(argv: list[str]) -> int:
    base = argv[1].rstrip("/") if len(argv) > 1 else "http://localhost:8000"
    secret = os.environ.get("JOBS_SECRET", "")
    with httpx.Client(base_url=base, timeout=60) as http:
        health = http.get("/health").json()
        check(health.get("status") == "ok", f"health (commit {health.get('commit')})")
        check(http.get("/ready").status_code == 200, "ready (database reachable)")
        check(http.get("/docs").status_code == 200, "interactive API docs")
        if not secret:
            print("JOBS_SECRET is not set: skipped the flow in the e2e-smoke studio.")
            return 0
        jobs = {"X-Jobs-Secret": secret}
        since = datetime.now(UTC) - timedelta(seconds=5)
        purge(http, jobs)
        try:
            flow(http, jobs)
        finally:
            purge(http, jobs)
        activity = expect(
            http.get("/internal/demo-activity", headers=jobs, params={"since": since.isoformat()}),
            200,
            "demo activity readable",
        )
        touched = {kind: n for kind, n in activity.items() if n}
        check(not touched, f"pulso-demo untouched during the run {touched or ''}".strip())
    print("Smoke test passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
