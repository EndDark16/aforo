"""Booking, cancellation, credits and idempotency against the real database (sections 5 and 9)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import asyncpg
import httpx
import pytest

from app.core.clock import FrozenClock
from app.core.db import Database
from tests import helpers
from tests.conftest import OWNER_URL, T0


async def _setup(
    client: httpx.AsyncClient, db: Database, capacity: int = 10, credits: int = 8
) -> tuple[helpers.Studio, helpers.Actor, uuid.UUID]:
    studio = await helpers.register_studio(client)
    await helpers.class_type(client, studio, capacity)
    await helpers.package(client, studio, credits=credits)
    buyer = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, buyer)
    sid = await helpers.session(db, studio, T0 + timedelta(days=1), capacity=capacity)
    return studio, buyer, sid


async def test_rule_01_capacity_never_exceeded(client: httpx.AsyncClient, db: Database) -> None:
    studio, first, sid = await _setup(client, db, capacity=1)
    second = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, second)
    assert (await helpers.book(client, first, sid)).status_code == 201
    full = await helpers.book(client, second, sid)
    assert full.status_code == 409
    assert full.json()["code"] == "SESSION_FULL" and full.json()["waitlist_available"] is True
    session = await client.get(f"/v1/sessions/{sid}", headers=second.headers)
    assert session.json()["booked_count"] == 1 and session.json()["spots_left"] == 0


async def test_rule_01_database_check_rejects_overbooking(client: httpx.AsyncClient, db: Database) -> None:
    _studio, _, sid = await _setup(client, db, capacity=1)
    conn = await asyncpg.connect(OWNER_URL)
    try:
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute("UPDATE class_sessions SET booked_count = 2 WHERE id = $1", sid)
    finally:
        await conn.close()


async def test_rule_02_one_active_booking_per_person(client: httpx.AsyncClient, db: Database) -> None:
    _, buyer, sid = await _setup(client, db)
    assert (await helpers.book(client, buyer, sid)).status_code == 201
    again = await helpers.book(client, buyer, sid)
    assert again.status_code == 409 and again.json()["code"] == "ALREADY_BOOKED"


async def test_rule_03_consumes_the_lot_that_expires_first(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio, buyer, sid = await _setup(client, db)
    short = await helpers.package(client, studio, credits=2, validity_days=5)
    sale = await helpers.sell(client, studio, buyer, short)
    await helpers.book(client, buyer, sid)
    credits = (await client.get("/v1/me/credits", headers=buyer.headers)).json()
    by_id = {lot["id"]: lot for lot in credits["lots"]}
    assert by_id[sale["lot"]["id"]]["remaining"] == 1
    assert credits["available"] == 9


async def test_rule_03_no_credits_rejected_and_seat_released(client: httpx.AsyncClient, db: Database) -> None:
    studio, _, sid = await _setup(client, db, capacity=1)
    broke = await helpers.register_client(client, studio)
    response = await helpers.book(client, broke, sid)
    assert response.status_code == 409 and response.json()["code"] == "NO_CREDITS"
    session = await client.get(f"/v1/sessions/{sid}", headers=broke.headers)
    assert session.json()["booked_count"] == 0


async def test_rule_04_remaining_never_negative_db_check(client: httpx.AsyncClient, db: Database) -> None:
    await _setup(client, db)
    conn = await asyncpg.connect(OWNER_URL)
    try:
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute("UPDATE credit_lots SET remaining = -1")
    finally:
        await conn.close()


async def test_rule_05_on_time_cancel_refunds_same_lot(client: httpx.AsyncClient, db: Database) -> None:
    _, buyer, sid = await _setup(client, db)
    booking = (await helpers.book(client, buyer, sid)).json()
    cancelled = await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=buyer.headers)
    assert cancelled.status_code == 200
    body = cancelled.json()
    assert body["late"] is False and body["credit_refunded"] is True
    assert body["booking"]["status"] == "cancelled"
    assert (await client.get("/v1/me/credits", headers=buyer.headers)).json()["available"] == 8
    ledger = (await client.get("/v1/me/ledger", headers=buyer.headers)).json()["items"]
    assert [e["reason"] for e in ledger] == ["refund", "booking", "purchase"]
    assert ledger[1]["class_name"]
    assert await helpers.ledger_balanced(db, buyer.studio_id)


async def test_rule_05_refund_skipped_when_lot_expired(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    studio = await helpers.register_studio(client)
    await helpers.class_type(client, studio)
    pkg = await helpers.package(client, studio, credits=2, validity_days=1)
    buyer = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, buyer, pkg)
    sid = await helpers.session(db, studio, T0 + timedelta(days=3))
    booking = (await helpers.book(client, buyer, sid)).json()
    clock.advance(days=2)  # the lot expired at the end of the next local day
    await helpers.relogin(client, studio, buyer)
    body = (await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=buyer.headers)).json()
    assert body["late"] is False and body["credit_refunded"] is False
    ledger = (await client.get("/v1/me/ledger", headers=buyer.headers)).json()["items"]
    assert ledger[0]["reason"] == "refund_skipped_expired" and ledger[0]["delta"] == 0
    assert await helpers.ledger_balanced(db, studio.id)


async def test_rule_06_late_cancel_keeps_credit(client: httpx.AsyncClient, db: Database, clock: FrozenClock) -> None:
    studio, buyer, sid = await _setup(client, db)
    booking = (await helpers.book(client, buyer, sid)).json()
    clock.advance(hours=20)  # 4h before start, cutoff is 6h
    await helpers.relogin(client, studio, buyer)
    body = (await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=buyer.headers)).json()
    assert body["late"] is True and body["credit_refunded"] is False
    assert body["booking"]["status"] == "cancelled_late"
    assert (await client.get("/v1/me/credits", headers=buyer.headers)).json()["available"] == 7
    session = await client.get(f"/v1/sessions/{sid}", headers=buyer.headers)
    assert session.json()["booked_count"] == 0


async def test_cancel_rules_of_state(client: httpx.AsyncClient, db: Database, clock: FrozenClock) -> None:
    studio, buyer, sid = await _setup(client, db)
    other = await helpers.register_client(client, studio)
    booking = (await helpers.book(client, buyer, sid)).json()
    assert (await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=other.headers)).status_code == 404
    staff = await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=studio.owner.headers)
    assert staff.status_code == 200
    twice = await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=buyer.headers)
    assert twice.json()["code"] == "INVALID_STATE_TRANSITION"
    again = (await helpers.book(client, buyer, sid)).json()
    clock.advance(days=1, minutes=1)
    await helpers.relogin(client, studio, buyer)
    started = await client.post(f"/v1/bookings/{again['id']}/cancel", headers=buyer.headers)
    assert started.json()["code"] == "INVALID_STATE_TRANSITION"
    assert (await client.post(f"/v1/bookings/{uuid.uuid4()}/cancel", headers=buyer.headers)).status_code == 404


async def test_rule_09_booking_window(client: httpx.AsyncClient, db: Database, clock: FrozenClock) -> None:
    studio, buyer, _ = await _setup(client, db)
    far = await helpers.session(db, studio, T0 + timedelta(days=8))
    assert (await helpers.book(client, buyer, far)).json()["code"] == "BOOKING_WINDOW_CLOSED"
    soon = await helpers.session(db, studio, T0 + timedelta(minutes=59))
    assert (await helpers.book(client, buyer, soon)).json()["code"] == "BOOKING_WINDOW_CLOSED"
    clock.advance(days=1)
    await helpers.relogin(client, studio, buyer)
    assert (await helpers.book(client, buyer, far)).status_code == 201


async def test_rule_09_cancelled_session_not_bookable(client: httpx.AsyncClient, db: Database) -> None:
    studio, buyer, sid = await _setup(client, db)
    await client.post(f"/v1/sessions/{sid}/cancel", headers=studio.owner.headers)
    assert (await helpers.book(client, buyer, sid)).json()["code"] == "SESSION_NOT_BOOKABLE"
    assert (await helpers.book(client, buyer, uuid.uuid4())).status_code == 404


async def test_rule_12_ledger_matches_lots_after_many_operations(client: httpx.AsyncClient, db: Database) -> None:
    studio, buyer, _ = await _setup(client, db)
    ids = [await helpers.session(db, studio, T0 + timedelta(days=1, hours=h)) for h in range(4)]
    bookings = [(await helpers.book(client, buyer, sid)).json() for sid in ids]
    await client.post(f"/v1/bookings/{bookings[0]['id']}/cancel", headers=buyer.headers)
    assert await helpers.ledger_balanced(db, studio.id)
    me = (await client.get("/v1/me", headers=buyer.headers)).json()
    assert me["credits_available"] == 8 - 3


async def test_rule_12_ledger_is_append_only_for_the_app_role(client: httpx.AsyncClient, db: Database) -> None:
    studio, _, _ = await _setup(client, db)
    from sqlalchemy.exc import ProgrammingError

    for statement in ("UPDATE credit_ledger SET delta = 100", "DELETE FROM credit_ledger", "DELETE FROM audit_log"):
        with pytest.raises(ProgrammingError, match="permission denied"):
            async with db.tenant(studio.id) as uow:
                await uow.execute(statement)


async def test_idempotency_same_key_same_body_replays(client: httpx.AsyncClient, db: Database) -> None:
    _, buyer, sid = await _setup(client, db)
    key = str(uuid.uuid4())
    first = await helpers.book(client, buyer, sid, key=key)
    second = await helpers.book(client, buyer, sid, key=key)
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert (await client.get("/v1/me/credits", headers=buyer.headers)).json()["available"] == 7


async def test_idempotency_replays_business_errors(client: httpx.AsyncClient, db: Database) -> None:
    studio, _, sid = await _setup(client, db)
    broke = await helpers.register_client(client, studio)
    key = str(uuid.uuid4())
    first = await helpers.book(client, broke, sid, key=key)
    await helpers.sell(client, studio, broke)
    second = await helpers.book(client, broke, sid, key=key)
    assert first.status_code == second.status_code == 409
    assert second.json()["code"] == "NO_CREDITS"
    assert second.headers["content-type"].startswith("application/problem+json")


async def test_idempotency_key_reused_with_other_body(client: httpx.AsyncClient, db: Database) -> None:
    studio, buyer, sid = await _setup(client, db)
    other = await helpers.session(db, studio, T0 + timedelta(days=2))
    key = str(uuid.uuid4())
    await helpers.book(client, buyer, sid, key=key)
    reused = await helpers.book(client, buyer, other, key=key)
    assert reused.status_code == 422 and reused.json()["code"] == "IDEMPOTENCY_KEY_REUSED"


async def test_idempotency_key_required(client: httpx.AsyncClient, db: Database) -> None:
    studio, buyer, sid = await _setup(client, db)
    missing = await client.post("/v1/bookings", headers=buyer.headers, json={"session_id": str(sid)})
    assert missing.status_code == 400 and missing.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    no_key_purchase = await client.post(
        "/v1/purchases",
        headers=studio.owner.headers,
        json={"client_id": str(buyer.user_id), "package_id": str(studio.package_ids[0]), "method": "cash"},
    )
    assert no_key_purchase.status_code == 400


async def test_my_bookings_upcoming_and_past(client: httpx.AsyncClient, db: Database, clock: FrozenClock) -> None:
    studio, buyer, sid = await _setup(client, db)
    await helpers.book(client, buyer, sid)
    mine = (await client.get("/v1/bookings/me", headers=buyer.headers)).json()
    assert len(mine["upcoming"]) == 1 and mine["past"] == []
    assert mine["upcoming"][0]["late_cancel_from"]
    clock.advance(days=2)
    await helpers.relogin(client, studio, buyer)
    mine = (await client.get("/v1/bookings/me", headers=buyer.headers)).json()
    assert mine["upcoming"] == [] and len(mine["past"]) == 1


async def test_calendar_flags_for_client(client: httpx.AsyncClient, db: Database) -> None:
    _, buyer, sid = await _setup(client, db)
    await helpers.book(client, buyer, sid)
    params = {"from": T0.isoformat(), "to": (T0 + timedelta(days=7)).isoformat()}
    cal = (await client.get("/v1/sessions", headers=buyer.headers, params=params)).json()
    assert cal[0]["my_booking_status"] == "confirmed" and cal[0]["spots_left"] == 9
    bad = await client.get(
        "/v1/sessions",
        headers=buyer.headers,
        params={"from": T0.isoformat(), "to": (T0 + timedelta(days=70)).isoformat()},
    )
    assert bad.status_code == 422
    backwards = await client.get(
        "/v1/sessions", headers=buyer.headers, params={"from": T0.isoformat(), "to": T0.isoformat()}
    )
    assert backwards.status_code == 422


async def test_sessions_expose_booking_window(client: httpx.AsyncClient, db: Database) -> None:
    """Regression: the calendar offered booking on classes whose window had already closed."""
    studio, buyer, sid = await _setup(client, db)
    params = {"from": T0.isoformat(), "to": (T0 + timedelta(days=7)).isoformat()}
    for headers in (buyer.headers, studio.owner.headers):
        cal = (await client.get("/v1/sessions", headers=headers, params=params)).json()
        starts = datetime.fromisoformat(cal[0]["starts_at"])
        assert datetime.fromisoformat(cal[0]["booking_closes_at"]) == starts - timedelta(minutes=60)
        assert datetime.fromisoformat(cal[0]["booking_opens_at"]) == starts - timedelta(days=7)
    one = (await client.get(f"/v1/sessions/{sid}", headers=buyer.headers)).json()
    assert one["booking_closes_at"] and one["booking_opens_at"]


async def test_purchases_list_and_package_rules(client: httpx.AsyncClient, db: Database) -> None:
    studio, buyer, _ = await _setup(client, db)
    listed = (await client.get("/v1/purchases", headers=studio.owner.headers)).json()
    assert listed["items"][0]["client_name"] and listed["items"][0]["amount_cop"] == 140000
    filtered = await client.get("/v1/purchases", headers=studio.owner.headers, params={"client_id": str(buyer.user_id)})
    assert len(filtered.json()["items"]) == 1
    pid = studio.package_ids[0]
    assert (await client.patch(f"/v1/packages/{pid}", headers=studio.owner.headers, json={"price_cop": 150000})).json()[
        "price_cop"
    ] == 150000
    assert (await client.patch(f"/v1/packages/{pid}", headers=studio.owner.headers, json={})).status_code == 200
    assert (
        await client.patch(f"/v1/packages/{pid}", headers=studio.owner.headers, json={"name": None})
    ).status_code == 422
    assert (await client.delete(f"/v1/packages/{pid}", headers=studio.owner.headers)).status_code == 204
    assert (await client.get(f"/v1/packages/{pid}", headers=buyer.headers)).status_code == 404
    assert (await client.get(f"/v1/packages/{pid}", headers=studio.owner.headers)).status_code == 200
    assert (await client.get("/v1/packages", headers=buyer.headers)).json() == []
    inactive = await client.post(
        "/v1/purchases",
        headers={**studio.owner.headers, **helpers_key()},
        json={"client_id": str(buyer.user_id), "package_id": str(pid), "method": "nequi"},
    )
    assert inactive.status_code == 404
    not_client = await client.post(
        "/v1/purchases",
        headers={**studio.owner.headers, **helpers_key()},
        json={"client_id": str(studio.owner.user_id), "package_id": str(pid), "method": "cash"},
    )
    assert not_client.status_code == 404
    missing = uuid.uuid4()
    for method in ("get", "delete"):
        assert (
            await client.request(method, f"/v1/packages/{missing}", headers=studio.owner.headers)
        ).status_code == 404
    assert (
        await client.patch(f"/v1/packages/{missing}", headers=studio.owner.headers, json={"active": True})
    ).status_code == 404


def helpers_key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def test_coach_can_sell(client: httpx.AsyncClient, db: Database) -> None:
    studio, buyer, _ = await _setup(client, db)
    coach, temp = await helpers.create_coach(client, studio)
    changed = await client.post(
        "/v1/auth/change-password",
        headers=coach.headers,
        json={"current_password": temp, "new_password": "coach-new-password"},
    )
    headers = {"Authorization": f"Bearer {changed.json()['access_token']}", **helpers_key()}
    sale = await client.post(
        "/v1/purchases",
        headers=headers,
        json={
            "client_id": str(buyer.user_id),
            "package_id": str(studio.package_ids[0]),
            "method": "transfer",
            "note": "Pago en caja",
        },
    )
    assert sale.status_code == 201 and sale.json()["sold_by"] == str(coach.user_id)


async def test_ledger_order_is_stable_for_same_timestamp_and_pages(client: httpx.AsyncClient, db: Database) -> None:
    """Regression: entries written at the same instant were ordered by random id."""
    _studio, buyer, sid = await _setup(client, db)
    for _ in range(5):
        booking = (await helpers.book(client, buyer, sid)).json()
        await client.post(f"/v1/bookings/{booking['id']}/cancel", headers=buyer.headers)
    full = (await client.get("/v1/me/ledger", headers=buyer.headers)).json()["items"]
    assert [e["reason"] for e in full] == ["refund", "booking"] * 5 + ["purchase"]
    seen: list[str] = []
    cursor = None
    while True:
        params = {"limit": 3, **({"cursor": cursor} if cursor else {})}
        page = (await client.get("/v1/me/ledger", headers=buyer.headers, params=params)).json()
        seen += [e["id"] for e in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == [e["id"] for e in full]
