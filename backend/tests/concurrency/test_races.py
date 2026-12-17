"""Race conditions against real Postgres row locks (section 15).

Each scenario runs CONCURRENCY_REPEAT times (20 in CI). Requests are fired with asyncio.gather
through the ASGI app, so every request gets its own pooled connection and transaction.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from collections import Counter
from datetime import timedelta
from typing import Any

import httpx
import pytest

from app.core.db import Database
from app.core.outbox import OutboxDispatcher
from app.modules.notifications.email import StoreOnlySender
from app.modules.notifications.service import make_handler
from tests import helpers
from tests.conftest import T0
from tests.helpers import Actor, Studio

pytestmark = pytest.mark.concurrency
REPEAT = range(int(os.environ.get("CONCURRENCY_REPEAT", "1")))


async def clients(client: httpx.AsyncClient, app: Any, studio: Studio, n: int, *, credits: bool = True) -> list[Actor]:
    people = []
    for _ in range(n):
        app.state.auth_limiter.reset()  # registration is rate limited per IP; this is fixture setup
        person = await helpers.register_client(client, studio)
        if credits:
            await helpers.sell(client, studio, person)
        people.append(person)
    return people


async def session_state(db: Database, studio: Studio, sid: uuid.UUID) -> tuple[int, int, int]:
    async with db.tenant(studio.id) as uow:
        row = await uow.one(
            "SELECT s.booked_count, s.capacity, "
            "(SELECT count(*) FROM bookings b WHERE b.session_id = s.id AND b.status = 'confirmed') AS confirmed, "
            "(SELECT count(*) FROM waitlist_entries w WHERE w.session_id = s.id AND w.status = 'offered') AS offers "
            "FROM class_sessions s WHERE s.id = :id",
            {"id": sid},
        )
    assert row.booked_count == row.confirmed + row.offers, "booked_count drifted from bookings + held offers"
    return int(row.booked_count), int(row.capacity), int(row.confirmed)


@pytest.mark.parametrize("attempt", REPEAT)
async def test_fifty_clients_race_for_three_spots(
    client: httpx.AsyncClient, db: Database, app: Any, attempt: int
) -> None:
    studio = await helpers.ready_studio(client, capacity=3)
    sid = await helpers.session(db, studio, T0 + timedelta(days=1), capacity=3)
    people = await clients(client, app, studio, 50)
    responses = await asyncio.gather(*(helpers.book(client, p, sid) for p in people))
    codes = Counter(r.status_code for r in responses)
    assert codes == {201: 3, 409: 47}
    assert {r.json()["code"] for r in responses if r.status_code == 409} == {"SESSION_FULL"}
    booked, capacity, confirmed = await session_state(db, studio, sid)
    assert booked == confirmed == capacity == 3
    assert await helpers.ledger_balanced(db, studio.id)


@pytest.mark.parametrize("attempt", REPEAT)
async def test_one_credit_ten_sessions(client: httpx.AsyncClient, db: Database, app: Any, attempt: int) -> None:
    studio = await helpers.ready_studio(client)
    single = await helpers.package(client, studio, credits=1)
    person = (await clients(client, app, studio, 1, credits=False))[0]
    await helpers.sell(client, studio, person, single)
    sids = [await helpers.session(db, studio, T0 + timedelta(days=1, hours=h)) for h in range(10)]
    responses = await asyncio.gather(*(helpers.book(client, person, s) for s in sids))
    codes = Counter(r.status_code for r in responses)
    assert codes == {201: 1, 409: 9}
    assert {r.json()["code"] for r in responses if r.status_code == 409} == {"NO_CREDITS"}
    seats = [await session_state(db, studio, s) for s in sids]
    assert sum(b for b, _, _ in seats) == 1  # failed attempts released their seat
    assert (await client.get("/v1/me/credits", headers=person.headers)).json()["available"] == 0
    assert await helpers.ledger_balanced(db, studio.id)


@pytest.mark.parametrize("attempt", REPEAT)
async def test_same_idempotency_key_twenty_times(
    client: httpx.AsyncClient, db: Database, app: Any, attempt: int
) -> None:
    studio = await helpers.ready_studio(client)
    sid = await helpers.session(db, studio, T0 + timedelta(days=1))
    person = (await clients(client, app, studio, 1))[0]
    key = str(uuid.uuid4())
    responses = await asyncio.gather(*(helpers.book(client, person, sid, key=key) for _ in range(20)))
    assert {r.status_code for r in responses} == {201}
    assert len({r.json()["id"] for r in responses}) == 1
    booked, _, confirmed = await session_state(db, studio, sid)
    assert booked == confirmed == 1
    assert (await client.get("/v1/me/credits", headers=person.headers)).json()["available"] == 7


@pytest.mark.parametrize("attempt", REPEAT)
async def test_cancel_and_book_race_with_waitlist(
    client: httpx.AsyncClient, db: Database, app: Any, attempt: int
) -> None:
    studio = await helpers.ready_studio(client, capacity=2)
    sid = await helpers.session(db, studio, T0 + timedelta(days=1), capacity=2)
    holders = await clients(client, app, studio, 2)
    bookings = [(await helpers.book(client, h, sid)).json() for h in holders]
    waiters = await clients(client, app, studio, 3)
    for w in waiters:
        assert (await client.post(f"/v1/sessions/{sid}/waitlist", headers=w.headers)).status_code == 201
    outsiders = await clients(client, app, studio, 5)
    cancels = [
        client.post(f"/v1/bookings/{b['id']}/cancel", headers=h.headers) for b, h in zip(bookings, holders, strict=True)
    ]
    grabs = [helpers.book(client, o, sid) for o in outsiders]
    results = await asyncio.gather(*cancels, *grabs)
    assert all(r.status_code == 200 for r in results[:2])
    # Freed seats go to the waitlist (in order), never to people who were not queued.
    assert all(r.status_code == 409 for r in results[2:])
    booked, capacity, confirmed = await session_state(db, studio, sid)
    assert booked == capacity == 2 and confirmed == 0
    offered = [(await client.get("/v1/waitlist/me", headers=w.headers)).json()[0]["status"] for w in waiters]
    assert offered == ["offered", "offered", "waiting"]
    entry_ids = [(await client.get("/v1/waitlist/me", headers=w.headers)).json()[0]["id"] for w in waiters[:2]]
    accepts = await asyncio.gather(
        *(
            client.post(f"/v1/waitlist/{eid}/accept", headers={**w.headers, "Idempotency-Key": str(uuid.uuid4())})
            for eid, w in zip(entry_ids, waiters[:2], strict=True)
        )
    )
    assert [r.status_code for r in accepts] == [201, 201]
    booked, capacity, confirmed = await session_state(db, studio, sid)
    assert booked == confirmed == 2
    assert await helpers.ledger_balanced(db, studio.id)


@pytest.mark.parametrize("attempt", REPEAT)
async def test_two_dispatchers_process_each_event_once(
    client: httpx.AsyncClient, db: Database, app: Any, attempt: int
) -> None:
    studio = await helpers.ready_studio(client)
    people = await clients(client, app, studio, 6)
    sids = [await helpers.session(db, studio, T0 + timedelta(days=1, hours=h)) for h in range(3)]
    for p in people:
        for s in sids:
            await helpers.book(client, p, s)
    clock = app.state.clock
    handler = make_handler(StoreOnlySender(), clock)
    first = OutboxDispatcher(db, clock, handler, batch_size=5)
    second = OutboxDispatcher(db, clock, handler, batch_size=5)
    claimed = await asyncio.gather(first.drain(), second.drain(), first.drain(), second.drain())
    async with db.tenant(studio.id) as uow:
        events = await uow.scalar("SELECT count(*) FROM outbox_events")
        processed = await uow.scalar("SELECT count(*) FROM outbox_events WHERE processed_at IS NOT NULL")
        attempts = await uow.scalar("SELECT max(attempts) FROM outbox_events")
        dupes = await uow.scalar(
            "SELECT count(*) FROM (SELECT event_id, user_id FROM notifications GROUP BY 1, 2 HAVING count(*) > 1) d"
        )
    assert sum(claimed) == events == processed
    assert attempts == 1 and dupes == 0
