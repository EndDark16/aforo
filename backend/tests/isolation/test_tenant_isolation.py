"""Multi-tenant isolation (rule 11): RLS on every table and every route of the API."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy.exc import DBAPIError

from app.core.db import Database
from tests import helpers
from tests.conftest import T0
from tests.helpers import Actor, Studio

TENANT_TABLES = (
    "studio_members",
    "refresh_tokens",
    "class_types",
    "schedule_templates",
    "class_sessions",
    "packages",
    "purchases",
    "credit_lots",
    "credit_ledger",
    "bookings",
    "waitlist_entries",
    "notifications",
    "outbox_events",
    "audit_log",
    "idempotency_keys",
)
# Tables written by every fixture world (notifications need the dispatcher, which build_world drains).


@dataclass
class World:
    studio: Studio
    client: Actor
    coach: Actor
    ids: dict[str, uuid.UUID]


async def build_world(client: httpx.AsyncClient, db: Database, app: Any) -> World:
    """A studio with one row in every tenant table."""
    studio = await helpers.ready_studio(client, capacity=1)
    coach, temp = await helpers.create_coach(client, studio)
    changed = await client.post(
        "/v1/auth/change-password",
        headers=coach.headers,
        json={"current_password": temp, "new_password": helpers.PASSWORD},
    )
    coach.token = changed.json()["access_token"]
    person = await helpers.register_client(client, studio)
    waiter = await helpers.register_client(client, studio)
    for p in (person, waiter):
        await helpers.sell(client, studio, p)
    sid = await helpers.session(db, studio, T0 + timedelta(days=1), capacity=1)
    booking = (await helpers.book(client, person, sid)).json()
    await client.post(f"/v1/sessions/{sid}/waitlist", headers=waiter.headers)
    await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=person.headers)
    entry = (await client.get("/v1/waitlist/me", headers=waiter.headers)).json()[0]
    tpl = await client.post(
        "/v1/schedule-templates",
        headers=studio.owner.headers,
        json={"class_type_id": str(studio.class_type_id), "weekday": 2, "start_time": "07:00"},
    )
    await app.state.dispatcher.drain()
    inbox = (await client.get("/v1/notifications/me", headers=person.headers)).json()["items"]
    return World(
        studio=studio,
        client=person,
        coach=coach,
        ids={
            "coach_id": coach.user_id,
            "client_id": person.user_id,
            "user_id": person.user_id,
            "type_id": studio.class_type_id or uuid.uuid4(),
            "template_id": uuid.UUID(tpl.json()["id"]),
            "package_id": studio.package_ids[0],
            "booking_id": uuid.UUID(booking["id"]),
            "session_id": sid,
            "entry_id": uuid.UUID(entry["id"]),
            "notification_id": uuid.UUID(inbox[0]["id"]),
        },
    )


@pytest.fixture
async def worlds(client: httpx.AsyncClient, db: Database, app: Any) -> tuple[World, World]:
    return await build_world(client, db, app), await build_world(client, db, app)


async def test_rule_11_every_tenant_table_has_rows_and_hides_other_studio(
    db: Database, worlds: tuple[World, World]
) -> None:
    a, b = worlds
    for table in TENANT_TABLES:
        async with db.tenant(a.studio.id) as uow:
            own = await uow.scalar(f"SELECT count(*) FROM {table}")
            foreign = await uow.scalar(f"SELECT count(*) FROM {table} WHERE studio_id = :b", {"b": b.studio.id})
        assert own > 0, f"{table} has no rows for the fixture studio"
        assert foreign == 0, f"{table} leaks rows of another studio"
    async with db.tenant(a.studio.id) as uow:
        assert await uow.scalar("SELECT count(*) FROM studios") == 1


async def test_rule_11_without_context_nothing_is_visible(db: Database, worlds: tuple[World, World]) -> None:
    for table in (*TENANT_TABLES, "studios"):
        async with db.tenant(None) as uow:
            assert await uow.scalar(f"SELECT count(*) FROM {table}") == 0, table


async def test_rule_11_writes_into_another_studio_are_rejected(db: Database, worlds: tuple[World, World]) -> None:
    a, b = worlds
    with pytest.raises(DBAPIError, match="row-level security"):
        async with db.tenant(a.studio.id) as uow:
            await uow.execute(
                "INSERT INTO class_types (studio_id, name, default_capacity, duration_min, color) "
                "VALUES (:b, 'Intrusa', 5, 45, '#000000')",
                {"b": b.studio.id},
            )
    async with db.tenant(a.studio.id) as uow:
        moved = await uow.all(
            "UPDATE class_sessions SET capacity = 99 WHERE studio_id = :b RETURNING id", {"b": b.studio.id}
        )
        assert moved == []
    async with db.tenant(b.studio.id) as uow:
        assert await uow.scalar("SELECT max(capacity) FROM class_sessions") == 1


def _routes(app: Any) -> list[tuple[str, str]]:
    # /v1/public/* answers anyone about any studio on purpose (only its name and link):
    # tests/integration/test_public_studios.py covers what it may say.
    return [
        (method.upper(), path)
        for path, ops in app.openapi()["paths"].items()
        for method in ops
        if path.startswith("/v1/") and not path.startswith("/v1/public/")
    ]


async def test_rule_11_no_route_reaches_another_studio(
    client: httpx.AsyncClient, app: Any, worlds: tuple[World, World]
) -> None:
    """Every route with an id is called by A's owner, coach and client with B's ids: never 2xx."""
    a, b = worlds
    checked = 0
    for method, path in _routes(app):
        params = re.findall(r"{(\w+)}", path)
        if not params:
            continue
        url = path
        for name in params:
            url = url.replace(f"{{{name}}}", str(b.ids[name]))
        for actor in (a.studio.owner, a.coach, a.client):
            headers = {**actor.headers, "Idempotency-Key": str(uuid.uuid4())}
            body: dict[str, object] | None = {"__any__": 1} if method in ("POST", "PATCH") else None
            if path.endswith("/attendance"):
                body = {str(b.ids["booking_id"]): "attended"}
            if path.startswith("/v1/coaches/") or (path.startswith("/v1/sessions/{session_id}") and method == "PATCH"):
                body = {}
            response = await client.request(method, url, headers=headers, json=body)
            assert response.status_code in (401, 403, 404, 422), (method, path, actor.role, response.text)
            checked += 1
    assert checked >= 3 * 18


async def test_rule_11_listing_routes_only_show_own_data(
    client: httpx.AsyncClient, app: Any, worlds: tuple[World, World]
) -> None:
    a, b = worlds
    foreign = {str(v) for v in b.ids.values()} | {str(b.studio.id)}
    for method, path in _routes(app):
        if method != "GET" or "{" in path:
            continue
        for actor in (a.studio.owner, a.client):
            response = await client.get(path, headers=actor.headers, params=_params_for(path))
            text = response.text
            assert not any(f in text for f in foreign), (path, actor.role)


def _params_for(path: str) -> dict[str, str]:
    if path == "/v1/sessions":
        return {"from": (T0 - timedelta(days=1)).isoformat(), "to": (T0 + timedelta(days=7)).isoformat()}
    return {}


async def test_rule_11_token_of_other_studio_is_not_accepted_for_login(
    client: httpx.AsyncClient, worlds: tuple[World, World]
) -> None:
    a, b = worlds
    response = await client.post(
        "/v1/auth/login",
        json={"studio_slug": b.studio.slug, "email": a.client.email, "password": helpers.PASSWORD},
    )
    assert response.status_code == 401


async def test_app_role_cannot_bypass_rls(db: Database) -> None:
    async with db.tenant(None) as uow:
        row = await uow.one("SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user")
        assert (row.rolbypassrls, row.rolsuper) == (False, False)
        forced = await uow.all(
            "SELECT relname FROM pg_class WHERE relname = ANY(:t) AND relforcerowsecurity AND relrowsecurity",
            {"t": [*TENANT_TABLES, "studios"]},
        )
    assert len(forced) == len(TENANT_TABLES) + 1
