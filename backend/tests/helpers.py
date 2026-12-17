"""Test helpers that drive the public API (and a few direct inserts for fixtures)."""

from __future__ import annotations

import itertools
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import httpx

from app.core.db import Database
from app.modules.catalog import repository as catalog_repo

_counter = itertools.count(1)
PASSWORD = "correct-horse-battery"


@dataclass
class Actor:
    user_id: uuid.UUID
    studio_id: uuid.UUID
    role: str
    token: str
    email: str
    refresh_cookie: str | None = None

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@dataclass
class Studio:
    id: uuid.UUID
    slug: str
    owner: Actor
    class_type_id: uuid.UUID | None = None
    package_ids: list[uuid.UUID] = field(default_factory=list)


def _actor(response: httpx.Response) -> Actor:
    assert response.status_code in (200, 201), response.text
    body = response.json()
    return Actor(
        user_id=uuid.UUID(body["user"]["id"]),
        studio_id=uuid.UUID(body["studio"]["id"]),
        role=body["role"],
        token=body["access_token"],
        email=body["user"]["email"],
        refresh_cookie=response.cookies.get("aforo_refresh"),
    )


async def register_studio(client: httpx.AsyncClient, slug: str | None = None) -> Studio:
    n = next(_counter)
    slug = slug or f"studio-{n}-{uuid.uuid4().hex[:6]}"
    response = await client.post(
        "/v1/auth/register-studio",
        json={
            "studio_name": f"Estudio {n}",
            "studio_slug": slug,
            "owner": {"full_name": f"Dueña {n}", "email": f"owner-{slug}@example.com", "password": PASSWORD},
        },
    )
    owner = _actor(response)
    return Studio(id=owner.studio_id, slug=slug, owner=owner)


async def register_client(client: httpx.AsyncClient, studio: Studio, name: str | None = None) -> Actor:
    n = next(_counter)
    response = await client.post(
        "/v1/auth/register",
        json={
            "studio_slug": studio.slug,
            "full_name": name or f"Cliente {n}",
            "email": f"client-{n}-{uuid.uuid4().hex[:6]}@example.com",
            "password": PASSWORD,
            "accept_privacy": True,
        },
    )
    return _actor(response)


async def create_coach(client: httpx.AsyncClient, studio: Studio) -> tuple[Actor, str]:
    n = next(_counter)
    email = f"coach-{n}-{uuid.uuid4().hex[:6]}@example.com"
    response = await client.post(
        "/v1/coaches", headers=studio.owner.headers, json={"full_name": f"Coach {n}", "email": email}
    )
    assert response.status_code == 201, response.text
    temp = response.json()["temporary_password"]
    login = await client.post("/v1/auth/login", json={"studio_slug": studio.slug, "email": email, "password": temp})
    return _actor(login), temp


async def relogin(client: httpx.AsyncClient, studio: Studio, *actors: Actor) -> None:
    """Issue fresh access tokens after a test moves the clock past their 15-minute life."""
    for actor in actors:
        response = await client.post(
            "/v1/auth/login", json={"studio_slug": studio.slug, "email": actor.email, "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        actor.token = response.json()["access_token"]


async def class_type(client: httpx.AsyncClient, studio: Studio, capacity: int = 10) -> uuid.UUID:
    response = await client.post(
        "/v1/class-types",
        headers=studio.owner.headers,
        json={"name": f"Clase {next(_counter)}", "default_capacity": capacity, "duration_min": 45},
    )
    assert response.status_code == 201, response.text
    studio.class_type_id = uuid.UUID(response.json()["id"])
    return studio.class_type_id


async def package(
    client: httpx.AsyncClient, studio: Studio, credits: int = 8, validity_days: int = 30, price: int = 140_000
) -> uuid.UUID:
    response = await client.post(
        "/v1/packages",
        headers=studio.owner.headers,
        json={
            "name": f"Paquete {next(_counter)}",
            "credits": credits,
            "validity_days": validity_days,
            "price_cop": price,
        },
    )
    assert response.status_code == 201, response.text
    pid = uuid.UUID(response.json()["id"])
    studio.package_ids.append(pid)
    return pid


async def sell(
    client: httpx.AsyncClient, studio: Studio, buyer: Actor, package_id: uuid.UUID | None = None
) -> dict[str, Any]:
    pid = package_id or studio.package_ids[0]
    response = await client.post(
        "/v1/purchases",
        headers={**studio.owner.headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"client_id": str(buyer.user_id), "package_id": str(pid), "method": "cash"},
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def session(
    db: Database, studio: Studio, starts_at: datetime, capacity: int = 10, duration_min: int = 45
) -> uuid.UUID:
    """Insert a one-off session directly (sessions are normally generated from templates)."""
    assert studio.class_type_id is not None
    async with db.tenant(studio.id) as uow:
        await catalog_repo.insert_session(
            uow,
            {
                "class_type_id": studio.class_type_id,
                "template_id": None,
                "coach_id": None,
                "starts_at": starts_at,
                "ends_at": starts_at + timedelta(minutes=duration_min),
                "capacity": capacity,
            },
        )
        row = await uow.one(
            "SELECT id FROM class_sessions WHERE starts_at = :s ORDER BY created_at DESC LIMIT 1", {"s": starts_at}
        )
    sid: uuid.UUID = row.id
    return sid


async def book(
    client: httpx.AsyncClient, actor: Actor, session_id: uuid.UUID, key: str | None = None
) -> httpx.Response:
    return await client.post(
        "/v1/bookings",
        headers={**actor.headers, "Idempotency-Key": key or str(uuid.uuid4())},
        json={"session_id": str(session_id)},
    )


async def ready_studio(client: httpx.AsyncClient, capacity: int = 10) -> Studio:
    studio = await register_studio(client)
    await class_type(client, studio, capacity)
    await package(client, studio)
    return studio


async def ledger_balanced(db: Database, studio_id: uuid.UUID) -> bool:
    async with db.tenant(studio_id) as uow:
        rows = await uow.all(
            "WITH l AS (SELECT client_id, sum(delta) s FROM credit_ledger GROUP BY client_id), "
            "k AS (SELECT client_id, sum(remaining) s FROM credit_lots GROUP BY client_id) "
            "SELECT 1 FROM l FULL JOIN k USING (client_id) WHERE coalesce(l.s,0) <> coalesce(k.s,0)"
        )
    return not rows
