"""The client's file for staff (audit I8) and booking history order (audit I12)."""

from __future__ import annotations

import uuid
from datetime import timedelta

import httpx

from app.core.clock import FrozenClock
from app.core.db import Database
from tests import helpers
from tests.conftest import T0


async def _booked(
    client: httpx.AsyncClient, db: Database, studio: helpers.Studio, member: helpers.Actor, hours: float
) -> tuple[uuid.UUID, uuid.UUID]:
    sid = await helpers.session(db, studio, T0 + timedelta(hours=hours))
    response = await helpers.book(client, member, sid)
    assert response.status_code == 201, response.text
    return sid, uuid.UUID(response.json()["id"])


async def test_upcoming_holds_only_confirmed_seats_and_history_is_newest_first(
    client: httpx.AsyncClient, db: Database
) -> None:
    studio = await helpers.ready_studio(client)
    member = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, member)
    _, keep = await _booked(client, db, studio, member, 30)
    _, drop = await _booked(client, db, studio, member, 50)
    _, later = await _booked(client, db, studio, member, 74)
    cancel = await client.post(f"/v1/bookings/{drop}/cancel", headers=member.headers)
    assert cancel.status_code == 200

    mine = (await client.get("/v1/bookings/me", headers=member.headers)).json()
    assert [b["id"] for b in mine["upcoming"]] == [str(keep), str(later)]
    assert [b["id"] for b in mine["past"]] == [str(drop)]
    detail = (await client.get(f"/v1/clients/{member.user_id}", headers=studio.owner.headers)).json()
    assert [b["id"] for b in detail["bookings"]["upcoming"]] == [str(keep), str(later)]


async def test_history_pages_from_the_most_recent_class(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio = await helpers.ready_studio(client)
    member = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, member)
    ids = [(await _booked(client, db, studio, member, h))[1] for h in (1.5, 3, 4.5)]
    clock.advance(hours=6)  # all three classes are over
    await helpers.relogin(client, studio, studio.owner, member)
    url = f"/v1/clients/{member.user_id}/bookings/history"
    first = (await client.get(url, headers=studio.owner.headers, params={"limit": 2})).json()
    assert [b["id"] for b in first["items"]] == [str(ids[2]), str(ids[1])]
    assert first["next_cursor"]
    second = (
        await client.get(url, headers=studio.owner.headers, params={"limit": 2, "cursor": first["next_cursor"]})
    ).json()
    assert [b["id"] for b in second["items"]] == [str(ids[0])]
    assert second["next_cursor"] is None
    own = (await client.get("/v1/bookings/me/history", headers=member.headers, params={"limit": 3})).json()
    assert [b["id"] for b in own["items"]] == [str(i) for i in reversed(ids)]


async def test_another_studio_cannot_read_the_history(client: httpx.AsyncClient) -> None:
    studio = await helpers.ready_studio(client)
    other = await helpers.ready_studio(client)
    member = await helpers.register_client(client, studio)
    response = await client.get(f"/v1/clients/{member.user_id}/bookings/history", headers=other.owner.headers)
    assert response.status_code == 404


async def test_staff_cancel_from_the_file_with_the_studio_policy(client: httpx.AsyncClient, db: Database) -> None:
    studio = await helpers.ready_studio(client)
    member = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, member)
    _, on_time = await _booked(client, db, studio, member, 30)
    _, late = await _booked(client, db, studio, member, 2)  # inside the 6-hour cut-off
    first = await client.post(f"/v1/bookings/{on_time}/cancel", headers=studio.owner.headers)
    assert first.json()["credit_refunded"] is True
    second = await client.post(f"/v1/bookings/{late}/cancel", headers=studio.owner.headers)
    assert second.json()["late"] is True
    assert second.json()["credit_refunded"] is False
    assert await helpers.ledger_balanced(db, studio.id)


async def test_client_list_shows_balance_next_expiry_and_last_visit(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio = await helpers.ready_studio(client)
    member = await helpers.register_client(client, studio)
    idle = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, member)
    sid, booking = await _booked(client, db, studio, member, 1.5)
    clock.advance(hours=2)
    await helpers.relogin(client, studio, studio.owner)
    marked = await client.post(
        f"/v1/sessions/{sid}/attendance",
        headers={**studio.owner.headers, "Idempotency-Key": str(uuid.uuid4())},
        json={str(booking): "attended"},
    )
    assert marked.status_code == 200, marked.text
    rows = {r["user_id"]: r for r in (await client.get("/v1/clients", headers=studio.owner.headers)).json()["items"]}
    mine = rows[str(member.user_id)]
    assert mine["credits_available"] == 7
    assert mine["next_expiry"] is not None
    assert mine["last_visit"] is not None
    assert rows[str(idle.user_id)]["credits_available"] == 0
    assert rows[str(idle.user_id)]["last_visit"] is None


async def test_each_lot_names_its_package_and_purchase_date(client: httpx.AsyncClient) -> None:
    studio = await helpers.ready_studio(client)
    member = await helpers.register_client(client, studio)
    sale = await helpers.sell(client, studio, member)
    lots = (await client.get("/v1/me/credits", headers=member.headers)).json()["lots"]
    assert lots[0]["package_name"].startswith("Paquete")
    assert lots[0]["purchased_at"] == sale["created_at"]


async def test_me_tells_the_client_the_studio_rules(client: httpx.AsyncClient) -> None:
    studio = await helpers.ready_studio(client)
    patched = await client.patch(
        "/v1/studio", headers=studio.owner.headers, json={"policies": {"offer_ttl_minutes": 45}}
    )
    assert patched.status_code == 200, patched.text
    member = await helpers.register_client(client, studio)
    me = (await client.get("/v1/me", headers=member.headers)).json()
    assert me["offer_ttl_minutes"] == 45
    assert me["cancel_cutoff_hours"] == 6
