"""Waitlist, attendance, studio cancellation and sweeps (rules 7, 8, 11, 13, 14)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import httpx

from app.core.clock import FrozenClock
from app.core.db import Database
from tests import helpers
from tests.conftest import T0, TEST_JOBS_SECRET
from tests.helpers import Actor, Studio

JOBS = {"X-Jobs-Secret": TEST_JOBS_SECRET}


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def full_class(
    client: httpx.AsyncClient, db: Database, *, waiting: int = 2, starts_in: timedelta = timedelta(days=1)
) -> tuple[Studio, Actor, dict[str, Any], uuid.UUID, list[Actor]]:
    """A 1-seat class: `holder` has the seat and `waiting` clients are queued in order."""
    studio = await helpers.ready_studio(client, capacity=1)
    sid = await helpers.session(db, studio, T0 + starts_in, capacity=1)
    holder = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, holder)
    booking = (await helpers.book(client, holder, sid)).json()
    queue = []
    for _ in range(waiting):
        person = await helpers.register_client(client, studio)
        await helpers.sell(client, studio, person)
        joined = await client.post(f"/v1/sessions/{sid}/waitlist", headers=person.headers)
        assert joined.status_code == 201, joined.text
        queue.append(person)
    return studio, holder, booking, sid, queue


async def entry_of(client: httpx.AsyncClient, actor: Actor) -> dict[str, Any]:
    entries = (await client.get("/v1/waitlist/me", headers=actor.headers)).json()
    assert len(entries) == 1
    result: dict[str, Any] = entries[0]
    return result


async def run_job(client: httpx.AsyncClient, name: str) -> dict[str, Any]:
    response = await client.post(f"/internal/jobs/{name}", headers=JOBS)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_rule_08_join_only_when_full_and_once(client: httpx.AsyncClient, db: Database) -> None:
    studio, holder, _, sid, queue = await full_class(client, db, waiting=1)
    assert (await entry_of(client, queue[0]))["queue_position"] == 1
    again = await client.post(f"/v1/sessions/{sid}/waitlist", headers=queue[0].headers)
    assert again.json()["code"] == "ALREADY_ON_WAITLIST"
    booked = await client.post(f"/v1/sessions/{sid}/waitlist", headers=holder.headers)
    assert booked.json()["code"] == "ALREADY_BOOKED"
    open_sid = await helpers.session(db, studio, T0 + timedelta(days=2), capacity=5)
    free = await client.post(f"/v1/sessions/{open_sid}/waitlist", headers=queue[0].headers)
    assert free.status_code == 409 and free.json()["code"] == "WAITLIST_NOT_ALLOWED"
    assert free.json()["spots_left"] == 5


async def test_rule_08_cancel_offers_seat_to_first_in_line(client: httpx.AsyncClient, db: Database) -> None:
    studio, holder, booking, sid, queue = await full_class(client, db)
    cancelled = await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    assert cancelled.json()["seat_offered_to_waitlist"] is True
    first, second = await entry_of(client, queue[0]), await entry_of(client, queue[1])
    assert first["status"] == "offered"
    assert second["status"] == "waiting" and second["queue_position"] == 1
    # Rule 1: the seat is held for the offer, so nobody else can book it.
    session = (await client.get(f"/v1/sessions/{sid}", headers=queue[1].headers)).json()
    assert session["booked_count"] == 1
    outsider = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, outsider)
    assert (await helpers.book(client, outsider, sid)).json()["code"] == "SESSION_FULL"


async def test_rule_08_accept_books_and_consumes_a_credit(client: httpx.AsyncClient, db: Database) -> None:
    _, holder, booking, sid, queue = await full_class(client, db)
    await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    entry = await entry_of(client, queue[0])
    idem = key()
    accepted = await client.post(f"/v1/waitlist/{entry['id']}/accept", headers={**queue[0].headers, **idem})
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["source"] == "waitlist" and accepted.json()["credits_available"] == 7
    replay = await client.post(f"/v1/waitlist/{entry['id']}/accept", headers={**queue[0].headers, **idem})
    assert replay.json() == accepted.json()
    twice = await client.post(f"/v1/waitlist/{entry['id']}/accept", headers={**queue[0].headers, **key()})
    assert twice.json()["code"] == "INVALID_STATE_TRANSITION"
    session = (await client.get(f"/v1/sessions/{sid}", headers=queue[0].headers)).json()
    assert session["booked_count"] == 1 and session["my_booking_status"] == "confirmed"
    assert await helpers.ledger_balanced(db, queue[0].studio_id)


async def test_rule_08_accept_without_credits_keeps_offer(client: httpx.AsyncClient, db: Database) -> None:
    studio, holder, booking, sid, _ = await full_class(client, db, waiting=0)
    broke = await helpers.register_client(client, studio)
    await client.post(f"/v1/sessions/{sid}/waitlist", headers=broke.headers)
    await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    entry = await entry_of(client, broke)
    response = await client.post(f"/v1/waitlist/{entry['id']}/accept", headers={**broke.headers, **key()})
    assert response.json()["code"] == "NO_CREDITS"
    assert (await entry_of(client, broke))["status"] == "offered"


async def test_rule_08_decline_passes_offer_to_next(client: httpx.AsyncClient, db: Database) -> None:
    _, holder, booking, sid, queue = await full_class(client, db)
    await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    entry = await entry_of(client, queue[0])
    declined = await client.post(f"/v1/waitlist/{entry['id']}/decline", headers=queue[0].headers)
    assert declined.json()["status"] == "left"
    assert (await entry_of(client, queue[1]))["status"] == "offered"
    again = await client.post(f"/v1/waitlist/{entry['id']}/decline", headers=queue[0].headers)
    assert again.json()["code"] == "INVALID_STATE_TRANSITION"
    other = await client.post(f"/v1/waitlist/{entry['id']}/decline", headers=queue[1].headers)
    assert other.status_code == 404
    # The last one declines too: nobody waits, so the seat is freed.
    last = await entry_of(client, queue[1])
    await client.post(f"/v1/waitlist/{last['id']}/decline", headers=queue[1].headers)
    session = (await client.get(f"/v1/sessions/{sid}", headers=holder.headers)).json()
    assert session["booked_count"] == 0


async def test_rule_08_leave_waiting_and_offered(client: httpx.AsyncClient, db: Database) -> None:
    _, holder, booking, sid, queue = await full_class(client, db)
    left = await client.delete(f"/v1/sessions/{sid}/waitlist", headers=queue[1].headers)
    assert left.json()["status"] == "left"
    assert (await client.delete(f"/v1/sessions/{sid}/waitlist", headers=queue[1].headers)).status_code == 404
    await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    await client.delete(f"/v1/sessions/{sid}/waitlist", headers=queue[0].headers)
    session = (await client.get(f"/v1/sessions/{sid}", headers=holder.headers)).json()
    assert session["booked_count"] == 0


async def test_rule_08_expired_offer_moves_to_next_via_sweep(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio, holder, booking, _sid, queue = await full_class(client, db)
    await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    entry = await entry_of(client, queue[0])
    clock.advance(minutes=31)
    await helpers.relogin(client, studio, *queue)
    late = await client.post(f"/v1/waitlist/{entry['id']}/accept", headers={**queue[0].headers, **key()})
    assert late.json()["code"] == "OFFER_EXPIRED"
    result = await run_job(client, "expire-offers")
    assert result["items"] == 1 and result["status"] == "succeeded"
    assert (await client.get("/v1/waitlist/me", headers=queue[0].headers)).json() == []
    assert (await entry_of(client, queue[1]))["status"] == "offered"
    assert (await run_job(client, "expire-offers"))["items"] == 0  # idempotent


async def test_rule_08_offer_deadline_is_booking_close_when_class_is_near(
    client: httpx.AsyncClient, db: Database
) -> None:
    _, holder, booking, _, queue = await full_class(client, db, starts_in=timedelta(minutes=80))
    await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    entry = await entry_of(client, queue[0])
    assert entry["offer_expires_at"].startswith((T0 + timedelta(minutes=20)).isoformat()[:19])


async def test_rule_08_no_offer_without_useful_time(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio, holder, booking, sid, queue = await full_class(client, db, starts_in=timedelta(hours=3))
    clock.advance(hours=2, minutes=1)  # booking already closed: 59 minutes before start
    await helpers.relogin(client, studio, holder, *queue)
    cancelled = await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    assert cancelled.json()["seat_offered_to_waitlist"] is False
    assert (await entry_of(client, queue[0]))["status"] == "waiting"
    session = (await client.get(f"/v1/sessions/{sid}", headers=holder.headers)).json()
    assert session["booked_count"] == 0


async def test_capacity_increase_offers_new_seat(client: httpx.AsyncClient, db: Database) -> None:
    studio, _, _, sid, queue = await full_class(client, db)
    patched = await client.patch(f"/v1/sessions/{sid}", headers=studio.owner.headers, json={"capacity": 2})
    assert patched.status_code == 200
    assert patched.json()["booked_count"] == 2
    assert (await entry_of(client, queue[0]))["status"] == "offered"
    too_small = await client.patch(f"/v1/sessions/{sid}", headers=studio.owner.headers, json={"capacity": 1})
    assert too_small.status_code == 409
    move = await client.patch(
        f"/v1/sessions/{sid}", headers=studio.owner.headers, json={"starts_at": (T0 + timedelta(days=2)).isoformat()}
    )
    assert move.status_code == 409


async def test_rule_14_studio_cancel_refunds_and_closes_waitlist(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio, holder, _, sid, _queue = await full_class(client, db)
    clock.advance(hours=22)  # holder's cancellation would now be late; studio cancel still refunds
    await helpers.relogin(client, studio, studio.owner, holder)
    result = await client.post(f"/v1/sessions/{sid}/cancel", headers=studio.owner.headers)
    assert result.json() == {"session_id": str(sid), "bookings_cancelled": 1, "waitlist_expired": 2}
    assert (await client.get("/v1/me/credits", headers=holder.headers)).json()["available"] == 8
    mine = (await client.get("/v1/bookings/me", headers=holder.headers)).json()
    # A class the studio cancelled moves to the history at once (audit I12).
    assert mine["upcoming"] == []
    assert mine["past"][0]["status"] == "cancelled_by_studio"
    again = await client.post(f"/v1/sessions/{sid}/cancel", headers=studio.owner.headers)
    assert again.json()["code"] == "INVALID_STATE_TRANSITION"
    assert await helpers.ledger_balanced(db, studio.id)


async def test_rule_14_refund_revives_expired_lot_until_next_day(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio = await helpers.ready_studio(client)
    short = await helpers.package(client, studio, credits=1, validity_days=1)
    person = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, person, short)
    sid = await helpers.session(db, studio, T0 + timedelta(days=4))
    await helpers.book(client, person, sid)
    clock.advance(days=3)
    await helpers.relogin(client, studio, studio.owner, person)
    await client.post(f"/v1/sessions/{sid}/cancel", headers=studio.owner.headers)
    credits = (await client.get("/v1/me/credits", headers=person.headers)).json()
    assert credits["available"] == 1
    assert credits["lots"][0]["expires_at"] > (T0 + timedelta(days=3)).isoformat()


async def test_rule_07_and_13_attendance_and_blocking(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio = await helpers.ready_studio(client)
    person = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, person)
    sids = [await helpers.session(db, studio, T0 + timedelta(days=1, hours=h)) for h in range(4)]
    bookings = [(await helpers.book(client, person, s)).json() for s in sids]
    early = await client.post(
        f"/v1/sessions/{sids[0]}/attendance", headers=studio.owner.headers, json={bookings[0]["id"]: "no_show"}
    )
    assert early.json()["code"] == "INVALID_STATE_TRANSITION"
    clock.advance(days=1, hours=4)
    await helpers.relogin(client, studio, studio.owner, person)
    blocked: list[str] = []
    for sid, booking in zip(sids[:3], bookings[:3], strict=True):
        marked = await client.post(
            f"/v1/sessions/{sid}/attendance", headers=studio.owner.headers, json={booking["id"]: "no_show"}
        )
        assert marked.status_code == 200, marked.text
        blocked += marked.json()["clients_blocked"]
    assert blocked == [str(person.user_id)]
    # Correcting a mark is allowed (no_show -> attended) and idempotent marks are ignored.
    fix = await client.post(
        f"/v1/sessions/{sids[0]}/attendance", headers=studio.owner.headers, json={bookings[0]["id"]: "attended"}
    )
    assert fix.status_code == 200
    other = await helpers.session(db, studio, T0 + timedelta(days=3))
    refused = await helpers.book(client, person, other)
    assert refused.json()["code"] == "CLIENT_BLOCKED"
    detail = (await client.get(f"/v1/clients/{person.user_id}", headers=studio.owner.headers)).json()
    assert detail["no_shows_in_window"] == 2 and detail["client"]["blocked_until"]
    wrong = await client.post(
        f"/v1/sessions/{sids[3]}/attendance", headers=studio.owner.headers, json={bookings[0]["id"]: "attended"}
    )
    assert wrong.status_code == 404
    assert (
        await client.post(f"/v1/sessions/{sids[3]}/attendance", headers=studio.owner.headers, json={})
    ).status_code == 422
    assert (
        await client.post(
            f"/v1/sessions/{sids[3]}/attendance", headers=person.headers, json={bookings[3]["id"]: "attended"}
        )
    ).status_code == 403
    # The 4th class is closed by the sweep: attendance was not taken, so the client gets credit (attended).
    clock.advance(hours=4)
    assert (await run_job(client, "close-sessions"))["items"] >= 1
    await helpers.relogin(client, studio, studio.owner, person)
    roster = (await client.get(f"/v1/sessions/{sids[3]}/roster", headers=studio.owner.headers)).json()
    assert roster["bookings"][0]["status"] == "attended"
    closed = await client.post(
        f"/v1/sessions/{sids[3]}/attendance", headers=studio.owner.headers, json={bookings[3]["id"]: "no_show"}
    )
    assert closed.json()["code"] == "INVALID_STATE_TRANSITION"


async def test_rule_07_block_lifts_after_block_days(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio = await helpers.ready_studio(client)
    await client.patch("/v1/studio", headers=studio.owner.headers, json={"policies": {"no_show_limit": 1}})
    person = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, person)
    sid = await helpers.session(db, studio, T0 + timedelta(hours=2))
    booking = (await helpers.book(client, person, sid)).json()
    clock.advance(hours=3)
    await helpers.relogin(client, studio, studio.owner, person)
    await client.post(f"/v1/sessions/{sid}/attendance", headers=studio.owner.headers, json={booking["id"]: "no_show"})
    later = await helpers.session(db, studio, T0 + timedelta(days=7, hours=6))
    clock.advance(days=7)
    await helpers.relogin(client, studio, person)
    assert (await helpers.book(client, person, later)).status_code == 201


async def test_rule_13_sweep_marks_no_show_when_attendance_taken(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio = await helpers.ready_studio(client)
    a = await helpers.register_client(client, studio)
    b = await helpers.register_client(client, studio)
    for p in (a, b):
        await helpers.sell(client, studio, p)
    sid = await helpers.session(db, studio, T0 + timedelta(hours=2))
    ba = (await helpers.book(client, a, sid)).json()
    await helpers.book(client, b, sid)
    clock.advance(hours=2)
    await helpers.relogin(client, studio, studio.owner)
    await client.post(f"/v1/sessions/{sid}/attendance", headers=studio.owner.headers, json={ba["id"]: "attended"})
    clock.advance(hours=3)
    assert (await run_job(client, "close-sessions"))["items"] == 1
    assert (await run_job(client, "close-sessions"))["items"] == 0
    await helpers.relogin(client, studio, studio.owner)
    roster = (await client.get(f"/v1/sessions/{sid}/roster", headers=studio.owner.headers)).json()
    assert sorted(x["status"] for x in roster["bookings"]) == ["attended", "no_show"]
    assert (await client.get(f"/v1/sessions/{sid}", headers=studio.owner.headers)).json()["status"] == "completed"


async def test_rule_13_closing_expires_live_offers(client: httpx.AsyncClient, db: Database, clock: FrozenClock) -> None:
    studio, holder, booking, _sid, queue = await full_class(client, db, starts_in=timedelta(hours=3))
    await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    clock.advance(hours=6)
    await run_job(client, "close-sessions")
    await helpers.relogin(client, studio, *queue)
    assert (await client.get("/v1/waitlist/me", headers=queue[0].headers)).json() == []


async def test_rule_10_expire_credits_and_reminders(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio = await helpers.ready_studio(client)
    short = await helpers.package(client, studio, credits=3, validity_days=3)
    person = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, person, short)
    assert (await run_job(client, "credit-expiry-reminders"))["items"] == 0  # expires in more than 3 days
    clock.advance(days=1)
    assert (await run_job(client, "credit-expiry-reminders"))["items"] == 1
    assert (await run_job(client, "credit-expiry-reminders"))["items"] == 0
    clock.advance(days=3)
    assert (await run_job(client, "expire-credits"))["items"] == 1
    assert (await run_job(client, "expire-credits"))["items"] == 0
    await helpers.relogin(client, studio, person)
    ledger = (await client.get("/v1/me/ledger", headers=person.headers)).json()["items"]
    assert ledger[0]["reason"] == "expire" and ledger[0]["delta"] == -3
    assert await helpers.ledger_balanced(db, studio.id)


async def test_jobs_require_secret_and_known_name(client: httpx.AsyncClient) -> None:
    assert (await client.post("/internal/jobs/expire-offers")).status_code == 401
    assert (await client.post("/internal/jobs/expire-offers", headers={"X-Jobs-Secret": "nope"})).status_code == 401
    assert (await client.post("/internal/jobs/drop-db", headers=JOBS)).status_code == 404
    assert (await run_job(client, "purge-idempotency"))["status"] == "succeeded"


async def test_notifications_are_written_by_dispatcher(client: httpx.AsyncClient, db: Database, app: Any) -> None:
    _, holder, booking, _, queue = await full_class(client, db)
    await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=holder.headers)
    await app.state.dispatcher.drain()
    inbox = (await client.get("/v1/notifications/me", headers=queue[0].headers)).json()["items"]
    assert [n["template"] for n in inbox][:1] == ["waitlist.offered"]
    holder_inbox = (await client.get("/v1/notifications/me", headers=holder.headers)).json()["items"]
    templates = {n["template"] for n in holder_inbox}
    assert {"purchase.created", "booking.confirmed", "booking.cancelled"} <= templates
    # Re-processing never duplicates: processed events are not claimed again.
    assert await app.state.dispatcher.drain() == 0


async def test_outbox_retries_with_backoff_then_fails(db: Database, clock: FrozenClock) -> None:
    """Regression: new events are claimable at once even when the app clock is behind the DB clock."""
    from app.core.outbox import MAX_ATTEMPTS, OutboxDispatcher

    calls: list[str] = []

    async def broken(uow: Any, event: Any) -> None:
        calls.append(event.type)
        raise RuntimeError("smtp down")

    studio_id = uuid.uuid4()
    async with db.tenant(studio_id) as uow:
        await uow.execute(
            "INSERT INTO studios (id, name, slug, timezone) VALUES (:id, 'Outbox test', :slug, 'UTC')",
            {"id": studio_id, "slug": f"x-{studio_id.hex[:8]}"},
        )
        await uow.emit("booking.confirmed", {"client_id": str(uuid.uuid4())})
    dispatcher = OutboxDispatcher(db, clock, broken)
    assert await dispatcher.run_once() == 1
    assert await dispatcher.run_once() == 0  # waiting for backoff
    for _ in range(MAX_ATTEMPTS - 1):
        clock.advance(hours=1, seconds=1)
        assert await dispatcher.run_once() == 1
    clock.advance(days=1)
    assert await dispatcher.run_once() == 0  # failed for good
    assert len(calls) == MAX_ATTEMPTS
    async with db.tenant(studio_id) as uow:
        row = await uow.one("SELECT attempts, failed_at, last_error FROM outbox_events")
    assert row.attempts == MAX_ATTEMPTS and row.failed_at is not None and "smtp down" in row.last_error
