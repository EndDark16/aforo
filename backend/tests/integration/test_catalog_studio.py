from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx

from app.core.db import Database
from tests import helpers
from tests.conftest import T0


async def test_studio_policies_patch_validates_and_audits(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    got = await client.get("/v1/studio", headers=studio.owner.headers)
    assert got.json()["policies"]["cancel_cutoff_hours"] == 6
    patched = await client.patch(
        "/v1/studio",
        headers=studio.owner.headers,
        json={"name": "Nuevo nombre", "policies": {"cancel_cutoff_hours": 12}},
    )
    assert patched.status_code == 200
    assert patched.json()["policies"]["cancel_cutoff_hours"] == 12
    assert patched.json()["policies"]["offer_ttl_minutes"] == 30
    bad = await client.patch("/v1/studio", headers=studio.owner.headers, json={"policies": {"no_show_limit": 0}})
    assert bad.status_code == 422
    tz = await client.patch("/v1/studio", headers=studio.owner.headers, json={"timezone": "Mars/Base"})
    assert tz.status_code == 422
    same = await client.patch("/v1/studio", headers=studio.owner.headers, json={})
    assert same.json()["name"] == "Nuevo nombre"
    audit = await client.get("/v1/audit", headers=studio.owner.headers, params={"entity": "studio"})
    assert any(e["action"] == "studio.updated" for e in audit.json()["items"])


async def test_class_type_crud(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    tid = await helpers.class_type(client, studio, capacity=12)
    got = await client.get(f"/v1/class-types/{tid}", headers=studio.owner.headers)
    assert got.json()["default_capacity"] == 12
    patched = await client.patch(
        f"/v1/class-types/{tid}", headers=studio.owner.headers, json={"color": "#123456", "description": None}
    )
    assert patched.json()["color"] == "#123456"
    assert (
        await client.patch(f"/v1/class-types/{tid}", headers=studio.owner.headers, json={"name": None})
    ).status_code == 422
    assert (await client.patch(f"/v1/class-types/{tid}", headers=studio.owner.headers, json={})).status_code == 200
    bad = await client.post(
        "/v1/class-types", headers=studio.owner.headers, json={"name": "X1", "default_capacity": 5, "duration_min": 10}
    )
    assert bad.status_code == 422
    assert (await client.delete(f"/v1/class-types/{tid}", headers=studio.owner.headers)).status_code == 204
    listed = await client.get("/v1/class-types", headers=studio.owner.headers)
    assert listed.json() == []
    all_types = await client.get("/v1/class-types", headers=studio.owner.headers, params={"include_inactive": True})
    assert len(all_types.json()) == 1
    missing = uuid.uuid4()
    assert (await client.get(f"/v1/class-types/{missing}", headers=studio.owner.headers)).status_code == 404
    assert (
        await client.patch(f"/v1/class-types/{missing}", headers=studio.owner.headers, json={"color": "#000000"})
    ).status_code == 404
    assert (await client.delete(f"/v1/class-types/{missing}", headers=studio.owner.headers)).status_code == 404


async def test_templates_and_idempotent_generation(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    tid = await helpers.class_type(client, studio, capacity=8)
    coach, _ = await helpers.create_coach(client, studio)
    created = await client.post(
        "/v1/schedule-templates",
        headers=studio.owner.headers,
        json={"class_type_id": str(tid), "weekday": 1, "start_time": "18:00", "coach_id": str(coach.user_id)},
    )
    assert created.status_code == 201, created.text
    tpl = created.json()
    assert tpl["capacity"] == 8 and tpl["coach_name"]
    # Monday template at 06:00 local is already in the past at T0 (07:00 local) for this week.
    await client.post(
        "/v1/schedule-templates",
        headers=studio.owner.headers,
        json={"class_type_id": str(tid), "weekday": 0, "start_time": "06:00", "capacity": 4},
    )
    # A dry run says how many classes the button would create, and creates none (audit I14).
    preview = await client.post(
        "/v1/schedule/generate", headers=studio.owner.headers, json={"weeks": 2, "dry_run": True}
    )
    assert preview.json()["created"] == 3 and preview.json()["skipped_existing"] == 0
    first = await client.post("/v1/schedule/generate", headers=studio.owner.headers, json={"weeks": 2})
    assert first.status_code == 200
    assert first.json() == preview.json()
    assert first.json()["created"] == 3  # Tue wk1, Mon wk2, Tue wk2
    again = await client.post("/v1/schedule/generate", headers=studio.owner.headers, json={"weeks": 2})
    assert again.json() == {**first.json(), "created": 0, "skipped_existing": 3}
    repeat = await client.post(
        "/v1/schedule/generate", headers=studio.owner.headers, json={"weeks": 2, "dry_run": True}
    )
    assert repeat.json()["created"] == 0 and repeat.json()["skipped_existing"] == 3
    sessions = await client.get(
        "/v1/sessions",
        headers=studio.owner.headers,
        params={"from": T0.isoformat(), "to": (T0 + timedelta(days=14)).isoformat()},
    )
    starts = [s["starts_at"] for s in sessions.json()]
    assert datetime.fromisoformat(starts[0]) == datetime(2026, 3, 3, 23, 0, tzinfo=UTC)
    assert sessions.json()[0]["waitlist_count"] == 0
    patched = await client.patch(
        f"/v1/schedule-templates/{tpl['id']}", headers=studio.owner.headers, json={"capacity": 9, "coach_id": None}
    )
    assert patched.json()["capacity"] == 9 and patched.json()["coach_id"] is None
    assert (
        await client.patch(f"/v1/schedule-templates/{tpl['id']}", headers=studio.owner.headers, json={"weekday": None})
    ).status_code == 422
    got = await client.get(f"/v1/schedule-templates/{tpl['id']}", headers=studio.owner.headers)
    assert got.status_code == 200
    assert (await client.delete(f"/v1/schedule-templates/{tpl['id']}", headers=studio.owner.headers)).status_code == 204
    listed = await client.get("/v1/schedule-templates", headers=studio.owner.headers)
    assert [t["active"] for t in listed.json() if t["id"] == tpl["id"]] == [False]
    bad_weeks = await client.post("/v1/schedule/generate", headers=studio.owner.headers, json={"weeks": 9})
    assert bad_weeks.status_code == 422
    missing = uuid.uuid4()
    for method, url in (("get", f"/v1/schedule-templates/{missing}"), ("delete", f"/v1/schedule-templates/{missing}")):
        assert (await client.request(method, url, headers=studio.owner.headers)).status_code == 404
    assert (
        await client.patch(f"/v1/schedule-templates/{missing}", headers=studio.owner.headers, json={"capacity": 3})
    ).status_code == 404
    unknown_type = await client.post(
        "/v1/schedule-templates",
        headers=studio.owner.headers,
        json={"class_type_id": str(missing), "weekday": 1, "start_time": "08:00"},
    )
    assert unknown_type.status_code == 404


async def test_coaches_crud(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    coach, _ = await helpers.create_coach(client, studio)
    listed = await client.get("/v1/coaches", headers=studio.owner.headers)
    assert [c["user_id"] for c in listed.json()["items"]] == [str(coach.user_id)]
    patched = await client.patch(
        f"/v1/coaches/{coach.user_id}",
        headers=studio.owner.headers,
        json={"full_name": "Coach Renombrado", "active": False},
    )
    assert patched.json()["full_name"] == "Coach Renombrado" and patched.json()["active"] is False
    # An inactive coach can no longer refresh into the studio.
    refreshed = await client.post("/v1/auth/refresh", headers={"Cookie": f"aforo_refresh={coach.refresh_cookie}"})
    assert refreshed.status_code == 401
    dup = await client.post(
        "/v1/coaches", headers=studio.owner.headers, json={"full_name": "Dup", "email": coach.email}
    )
    assert dup.json()["code"] == "EMAIL_TAKEN"
    assert (
        await client.patch(f"/v1/coaches/{uuid.uuid4()}", headers=studio.owner.headers, json={"active": True})
    ).status_code == 404


async def test_existing_user_becomes_coach_without_temporary_password(client: httpx.AsyncClient) -> None:
    a = await helpers.register_studio(client)
    b = await helpers.register_studio(client)
    person = await helpers.register_client(client, a)
    created = await client.post(
        "/v1/coaches", headers=b.owner.headers, json={"full_name": "X Y", "email": person.email}
    )
    assert created.status_code == 201
    assert created.json()["temporary_password"] == ""


async def test_clients_list_search_and_detail(client: httpx.AsyncClient, db: Database) -> None:
    studio = await helpers.ready_studio(client)
    ana = await helpers.register_client(client, studio, name="Ana Buscable")
    await helpers.register_client(client, studio, name="Otro Cliente")
    await helpers.sell(client, studio, ana)
    sid = await helpers.session(db, studio, T0 + timedelta(days=1))
    await helpers.book(client, ana, sid)
    found = await client.get("/v1/clients", headers=studio.owner.headers, params={"q": "buscable"})
    assert [c["full_name"] for c in found.json()["items"]] == ["Ana Buscable"]
    page = await client.get("/v1/clients", headers=studio.owner.headers, params={"limit": 1})
    assert page.json()["next_cursor"]
    page2 = await client.get(
        "/v1/clients", headers=studio.owner.headers, params={"limit": 1, "cursor": page.json()["next_cursor"]}
    )
    assert page2.json()["items"][0]["user_id"] != page.json()["items"][0]["user_id"]
    detail = await client.get(f"/v1/clients/{ana.user_id}", headers=studio.owner.headers)
    body = detail.json()
    assert body["credits"]["available"] == 7
    assert len(body["bookings"]["upcoming"]) == 1
    assert body["no_shows_in_window"] == 0
    assert (await client.get(f"/v1/clients/{studio.owner.user_id}", headers=studio.owner.headers)).status_code == 404
    assert (await client.get("/v1/clients", headers=ana.headers)).status_code == 403
    assert (await client.get("/v1/clients", headers=studio.owner.headers, params={"cursor": "bad!"})).status_code == 422
