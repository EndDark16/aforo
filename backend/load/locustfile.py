"""Load test: many clients of one studio fighting over a few classes at the same time.

Run against a local API started with a high AUTH_RATE_LIMIT_PER_MINUTE (every simulated user
signs up from the same IP):

    uv run locust -f load/locustfile.py --headless -u 200 -r 20 -t 2m --host http://localhost:8000

Business refusals (class full, already booked, no credits left) are expected outcomes and count
as successes; anything else, including any 5xx, is a failure. After the run, check that no class
was oversold and every credit adds up with ``python -m scripts.admin verify-ledger``.
"""

from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import requests
from locust import HttpUser, between, events, task
from locust.env import Environment

PASSWORD = "carga-segura-2026"  # noqa: S105 - throwaway accounts in a disposable load-test studio
TZ = ZoneInfo("America/Bogota")
# Small classes so 200 people really compete for the last spots.
CAPACITY = 12
START_HOURS = (6, 8, 10, 12, 16, 18, 20)
EXPECTED = {"SESSION_FULL", "ALREADY_BOOKED", "NO_CREDITS", "ALREADY_ON_WAITLIST", "INVALID_STATE_TRANSITION"}


class Studio:
    slug = ""
    owner_token = ""
    package_id = ""
    window: tuple[str, str] = ("", "")


def _post(host: str, path: str, token: str | None = None, **kwargs: Any) -> Any:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = requests.post(f"{host}{path}", headers=headers, timeout=30, **kwargs)
    response.raise_for_status()
    return response.json()


def create_studio(environment: Environment, **_: Any) -> None:
    """One fresh studio per run, so repeated runs never mix their numbers."""
    host = environment.host or "http://localhost:8000"
    slug = f"carga-{uuid.uuid4().hex[:8]}"
    owner = _post(
        host,
        "/v1/auth/register-studio",
        json={
            "studio_name": "Estudio de carga",
            "studio_slug": slug,
            "owner": {"full_name": "Dueña Carga", "email": f"owner@{slug}.example.com", "password": PASSWORD},
        },
    )
    token = owner["access_token"]
    requests.patch(
        f"{host}/v1/studio",
        headers={"Authorization": f"Bearer {token}"},
        json={"policies": {"cancel_cutoff_hours": 0}},
        timeout=30,
    ).raise_for_status()
    kind = _post(
        host, "/v1/class-types", token, json={"name": "Spinning", "default_capacity": CAPACITY, "duration_min": 45}
    )
    package = _post(
        host, "/v1/packages", token, json={"name": "Carga", "credits": 20, "validity_days": 30, "price_cop": 100000}
    )
    tomorrow = (datetime.now(TZ) + timedelta(days=1)).date()
    for hour in START_HOURS:
        _post(
            host,
            "/v1/schedule-templates",
            token,
            json={"class_type_id": kind["id"], "weekday": tomorrow.weekday(), "start_time": f"{hour:02d}:00"},
        )
    _post(host, "/v1/schedule/generate", token, json={"weeks": 1})
    start = datetime.combine(tomorrow, datetime.min.time(), TZ).astimezone(UTC)
    Studio.slug, Studio.owner_token, Studio.package_id = slug, token, package["id"]
    Studio.window = (start.isoformat(), (start + timedelta(days=1)).isoformat())


events.test_start.add_listener(create_studio)  # type: ignore[no-untyped-call]  # locust ships no type hints


class Client(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self) -> None:
        email = f"{uuid.uuid4().hex[:12]}@{Studio.slug}.example.com"
        with self.client.post(
            "/v1/auth/register",
            json={
                "studio_slug": Studio.slug,
                "full_name": "Cliente Carga",
                "email": email,
                "password": PASSWORD,
                "accept_privacy": True,
            },
            name="POST /v1/auth/register",
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(f"register {response.status_code}")
                self.stop()
                return
            body = response.json()
        self.headers = {"Authorization": f"Bearer {body['access_token']}"}
        self.client.post(
            "/v1/purchases",
            headers={"Authorization": f"Bearer {Studio.owner_token}", "Idempotency-Key": str(uuid.uuid4())},
            json={"client_id": body["user"]["id"], "package_id": Studio.package_id, "method": "cash"},
            name="POST /v1/purchases",
        )
        self.sessions: list[dict[str, Any]] = []

    def _expected(self, response: Any) -> None:
        business_refusal = response.status_code == 409 and response.json().get("code") in EXPECTED
        if response.status_code < 400 or business_refusal:
            response.success()
        else:
            response.failure(f"{response.status_code} {response.text[:120]}")

    @task(4)
    def calendar(self) -> None:
        start, end = Studio.window
        response = self.client.get(
            "/v1/sessions", params={"from": start, "to": end}, headers=self.headers, name="GET /v1/sessions"
        )
        if response.ok:
            self.sessions = response.json()

    @task(4)
    def book(self) -> None:
        if not self.sessions:
            return
        target = random.choice(self.sessions)
        with self.client.post(
            "/v1/bookings",
            headers={**self.headers, "Idempotency-Key": str(uuid.uuid4())},
            json={"session_id": target["id"]},
            name="POST /v1/bookings",
            catch_response=True,
        ) as response:
            self._expected(response)

    @task(2)
    def my_bookings_and_cancel(self) -> None:
        response = self.client.get("/v1/bookings/me", headers=self.headers, name="GET /v1/bookings/me")
        upcoming = response.json().get("upcoming", []) if response.ok else []
        confirmed = [b for b in upcoming if b["status"] == "confirmed"]
        if confirmed and random.random() < 0.5:
            booking = random.choice(confirmed)
            with self.client.post(
                f"/v1/bookings/{booking['id']}/cancel",
                headers=self.headers,
                name="POST /v1/bookings/{id}/cancel",
                catch_response=True,
            ) as cancel:
                self._expected(cancel)

    @task(1)
    def me(self) -> None:
        self.client.get("/v1/me", headers=self.headers, name="GET /v1/me")
