"""Reports, audit and the demo tenant."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from app.core.clock import FrozenClock
from app.core.db import Database
from app.modules.demo import service as demo
from app.modules.demo.domain import CLIENTS, DEMO_SLUG
from app.modules.demo.service import RESET_LOCK_KEY
from app.modules.jobs import repository as jobs_repository
from app.modules.studios import service as studios
from scripts.admin import verify_ledger
from tests import helpers
from tests.conftest import T0, TEST_JOBS_SECRET


async def test_reports_reflect_activity(client: httpx.AsyncClient, db: Database, clock: FrozenClock) -> None:
    studio = await helpers.ready_studio(client, capacity=4)
    people = [await helpers.register_client(client, studio) for _ in range(3)]
    for p in people:
        await helpers.sell(client, studio, p)
    sid = await helpers.session(db, studio, T0 + timedelta(hours=2), capacity=4)
    bookings = [(await helpers.book(client, p, sid)).json() for p in people]
    clock.advance(hours=2, minutes=5)  # the class has started, so it counts as past occupancy
    await helpers.relogin(client, studio, studio.owner)
    await client.post(
        f"/v1/sessions/{sid}/attendance",
        headers=studio.owner.headers,
        json={bookings[0]["id"]: "no_show", bookings[1]["id"]: "attended"},
    )
    headers = studio.owner.headers

    summary = (await client.get("/v1/reports/summary", headers=headers)).json()
    assert summary["clients_total"] == 3 and summary["clients_with_credits"] == 3
    assert summary["sales_month"] == 3 and summary["revenue_month_cop"] == 3 * 140_000
    assert summary["no_shows_30d"] == 1 and summary["sessions_today"] == 1

    revenue = (await client.get("/v1/reports/revenue", headers=headers)).json()
    assert len(revenue["months"]) == 12 and revenue["months"][-1]["amount_cop"] == 420_000
    assert revenue["current_month_by_package"][0]["sales"] == 3

    occupancy = (await client.get("/v1/reports/occupancy", headers=headers)).json()
    assert occupancy["cells"] and occupancy["cells"][0]["occupancy"] == 0.75

    no_shows = (await client.get("/v1/reports/no-shows", headers=headers)).json()
    assert no_shows["by_client"][0]["client_id"] == str(people[0].user_id)
    assert no_shows["by_class"][0]["no_shows"] == 1

    expiring = (await client.get("/v1/reports/expiring-credits", headers=headers)).json()
    assert expiring == []
    clock.advance(days=26)
    await helpers.relogin(client, studio, studio.owner)
    expiring = (await client.get("/v1/reports/expiring-credits", headers=studio.owner.headers)).json()
    assert len(expiring) == 3

    coach, _temp = await helpers.create_coach(client, studio)
    assert (await client.get("/v1/reports/summary", headers=coach.headers)).status_code == 403


async def test_audit_log_lists_sensitive_actions_with_paging(client: httpx.AsyncClient) -> None:
    studio = await helpers.ready_studio(client)
    person = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, person)
    for hours in (1, 2, 3):
        await client.patch(
            "/v1/studio", headers=studio.owner.headers, json={"policies": {"cancel_cutoff_hours": hours}}
        )
    first = (await client.get("/v1/audit", headers=studio.owner.headers, params={"limit": 2})).json()
    assert len(first["items"]) == 2 and first["next_cursor"]
    rest = (
        await client.get(
            "/v1/audit", headers=studio.owner.headers, params={"limit": 100, "cursor": first["next_cursor"]}
        )
    ).json()
    actions = [e["action"] for e in first["items"] + rest["items"]]
    assert actions[:3] == ["studio.updated"] * 3
    assert "purchase.created" in actions
    assert first["items"][0]["after"]["policies"]["cancel_cutoff_hours"] == 3
    assert (await client.get("/v1/audit", headers=person.headers)).status_code == 403


@pytest.fixture
async def demo_seeded(db: Database, settings: Any) -> None:
    await demo.seed(db, now=T0, secret=settings.jwt_secret)


async def test_demo_seed_is_consistent_and_idempotent(db: Database, settings: Any, demo_seeded: None) -> None:
    assert await verify_ledger(db) == []
    first = await demo.seed(db, now=T0, secret=settings.jwt_secret)
    async with db.tenant(first) as uow:
        counts = await uow.one(
            "SELECT (SELECT count(*) FROM studio_members WHERE role = 'client') AS clients, "
            "(SELECT count(*) FROM studio_members WHERE role = 'coach') AS coaches, "
            "(SELECT count(*) FROM packages) AS packages, "
            "(SELECT count(*) FROM class_types) AS types, "
            "(SELECT count(*) FROM class_sessions WHERE starts_at > :now AND booked_count = capacity) AS full, "
            "(SELECT count(*) FROM waitlist_entries WHERE status = 'offered') AS offers, "
            "(SELECT count(*) FROM bookings WHERE status = 'no_show') AS no_shows, "
            "(SELECT count(*) FROM outbox_events WHERE processed_at IS NULL) AS pending, "
            "(SELECT count(*) FROM outbox_events WHERE processed_at IS NOT NULL) AS settled",
            {"now": T0},
        )
    assert (counts.clients, counts.coaches, counts.packages, counts.types) == (len(CLIENTS), 2, 3, 4)
    assert counts.full >= 1 and counts.offers == 1 and counts.no_shows > 0
    # Months of history are settled without e-mails; only today's activity reaches the demo inbox.
    assert counts.settled > 5 * counts.pending > 0


async def test_demo_history_looks_like_a_real_studio(db: Database, demo_seeded: None) -> None:
    """C3: six months of activity at believable hours, today's classes booked, and a few clients to follow up."""
    async with db.tenant(None) as uow:
        ref = await studios.find_by_slug(uow, DEMO_SLUG)
    assert ref is not None
    local = "AT TIME ZONE 'America/Bogota'"
    async with db.tenant(ref.id) as uow:
        row = await uow.one(
            "SELECT "
            f" (SELECT count(*) FROM purchases WHERE extract(hour FROM created_at {local}) NOT BETWEEN 6 AND 20) "
            "   AS sales_off_hours, "
            f" (SELECT count(*) FROM bookings WHERE extract(hour FROM created_at {local}) NOT BETWEEN 6 AND 21) "
            "   AS bookings_off_hours, "
            " (SELECT count(*) FROM bookings b JOIN class_sessions s ON s.id = b.session_id "
            "   WHERE s.starts_at - b.created_at < interval '1 hour' "
            "      OR s.starts_at - b.created_at > interval '7 days') AS bookings_off_window, "
            " (SELECT count(*) FROM bookings b JOIN credit_lots l ON l.id = b.lot_id "
            "   WHERE l.created_at > b.created_at) AS credits_used_before_sold, "
            " (SELECT count(*) FROM studio_members m WHERE "
            "   EXISTS (SELECT 1 FROM bookings b WHERE b.client_id = m.user_id AND b.created_at < m.created_at) OR "
            "   EXISTS (SELECT 1 FROM purchases p WHERE p.client_id = m.user_id AND p.created_at < m.created_at)) "
            "   AS active_before_joining, "
            f" (SELECT count(DISTINCT to_char(created_at {local}, 'YYYY-MM')) FROM purchases) AS sales_months, "
            " (SELECT count(*) FROM audit_log WHERE created_at > :now) AS audit_in_future, "
            " (SELECT count(*) FROM class_sessions WHERE starts_at >= :day AND starts_at < :day + interval '1 day' "
            "   AND status <> 'cancelled') AS today_classes, "
            " (SELECT count(*) FROM class_sessions WHERE starts_at >= :day AND starts_at < :day + interval '1 day' "
            "   AND status <> 'cancelled' AND booked_count = 0) AS today_empty, "
            " (SELECT count(DISTINCT client_id) FROM credit_lots WHERE remaining > 0 AND expires_at > :now "
            "   AND expires_at <= :now + interval '7 days') AS expiring_soon, "
            " (SELECT count(*) FROM studio_members WHERE blocked_until > :now) AS blocked",
            {"now": T0, "day": datetime(2026, 3, 2, 5, 0, tzinfo=T0.tzinfo)},
        )
        summary = await uow.one(
            "SELECT avg(least(booked_count::numeric / capacity, 1)) AS occupancy FROM class_sessions "
            "WHERE starts_at >= :since AND starts_at < :now",
            {"since": T0 - timedelta(days=30), "now": T0},
        )
    assert (row.sales_off_hours, row.bookings_off_hours, row.bookings_off_window) == (0, 0, 0)
    assert (row.credits_used_before_sold, row.active_before_joining, row.audit_in_future) == (0, 0, 0)
    assert row.sales_months >= 6
    assert row.today_classes == 5 and row.today_empty == 0  # Monday: five classes, all with people
    assert row.expiring_soon >= 3 and row.blocked >= 1
    assert 0.3 < summary.occupancy < 0.9


async def test_demo_login_roles_and_reset(client: httpx.AsyncClient, db: Database, demo_seeded: None, app: Any) -> None:
    for role in ("client", "coach", "owner"):
        response = await client.post("/v1/demo/login", json={"role": role})
        assert response.status_code == 200, response.text
        assert response.json()["role"] == role
        assert response.json()["studio"]["slug"] == DEMO_SLUG
    me = await client.post("/v1/demo/login", json={"role": "client"})
    headers = {"Authorization": f"Bearer {me.json()['access_token']}"}
    assert (await client.get("/v1/bookings/me", headers=headers)).json()["upcoming"]
    result = await client.post("/internal/jobs/reset-demo", headers={"X-Jobs-Secret": TEST_JOBS_SECRET})
    assert result.status_code == 200 and result.json()["status"] == "succeeded"
    # The old token's user no longer exists after the reset.
    assert (await client.get("/v1/bookings/me", headers=headers)).status_code in (401, 404)
    assert await verify_ledger(db) == []


async def test_concurrent_demo_reset_is_refused(client: httpx.AsyncClient, db: Database, demo_seeded: None) -> None:
    """Regression: an overlapping reset purged the tenant while another was seeding it."""
    async with db.engine.connect() as other:
        assert await other.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": RESET_LOCK_KEY})
        try:
            busy = await client.post("/internal/jobs/reset-demo", headers={"X-Jobs-Secret": TEST_JOBS_SECRET})
        finally:
            await other.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": RESET_LOCK_KEY})
            await other.commit()
    assert busy.status_code == 409
    assert "already running" in busy.json()["detail"]
    async with db.tenant(None) as uow:
        assert await studios.find_by_slug(uow, DEMO_SLUG) is not None  # nothing was purged
    after = await client.post("/internal/jobs/reset-demo", headers={"X-Jobs-Secret": TEST_JOBS_SECRET})
    assert after.status_code == 200 and after.json()["status"] == "succeeded"
    assert await verify_ledger(db) == []


async def test_demo_login_disabled_outside_demo_mode(client: httpx.AsyncClient, app: Any) -> None:
    app.state.settings.demo_mode = False
    try:
        response = await client.post("/v1/demo/login", json={"role": "client"})
    finally:
        app.state.settings.demo_mode = True
    assert response.status_code == 404


async def test_demo_purge_never_touches_other_studios(
    client: httpx.AsyncClient, db: Database, demo_seeded: None
) -> None:
    studio = await helpers.ready_studio(client)
    person = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, person)
    await demo.reset(db, clock=FrozenClock(T0), secret="x" * 40)
    assert (await client.get("/v1/me/credits", headers=person.headers)).json()["available"] == 8


async def test_purge_e2e_smoke_removes_only_that_studio(client: httpx.AsyncClient, db: Database) -> None:
    """The production E2E run creates `e2e-smoke`, uses it and wipes it, never touching others."""
    other = await helpers.ready_studio(client)
    smoke = await helpers.register_studio(client, slug="e2e-smoke")
    customer = await helpers.register_client(client, smoke)
    await helpers.package(client, smoke)
    jobs = {"X-Jobs-Secret": TEST_JOBS_SECRET}
    first = await client.post("/internal/jobs/purge-e2e-smoke", headers=jobs)
    assert first.status_code == 200 and first.json()["items"] == 1
    async with db.tenant(None) as uow:
        assert await studios.find_by_slug(uow, "e2e-smoke") is None
        assert await studios.find_by_slug(uow, other.slug) is not None
        assert await uow.scalar("SELECT count(*) FROM users WHERE id = :id", {"id": customer.user_id}) == 0
    again = await client.post("/internal/jobs/purge-e2e-smoke", headers=jobs)
    assert again.status_code == 200 and again.json()["items"] == 0


async def test_purge_function_refuses_real_studios(client: httpx.AsyncClient, db: Database) -> None:
    studio = await helpers.ready_studio(client)
    with pytest.raises(Exception, match="refusing to purge"):
        async with db.tenant(None) as uow:
            await uow.scalar("SELECT app_purge_studio(:slug)", {"slug": studio.slug})
    async with db.tenant(None) as uow:
        assert await studios.find_by_slug(uow, studio.slug) is not None


async def test_demo_activity_counts_what_people_create(
    client: httpx.AsyncClient, db: Database, demo_seeded: None, clock: FrozenClock
) -> None:
    jobs = {"X-Jobs-Secret": TEST_JOBS_SECRET}
    since = (T0 - timedelta(minutes=1)).isoformat()
    assert (await client.get("/internal/demo-activity", params={"since": since})).status_code == 401
    before = (await client.get("/internal/demo-activity", params={"since": since}, headers=jobs)).json()
    assert set(before) >= {"studio_recreated", "members", "purchases", "bookings", "audit_by_people"}
    login = await client.post("/v1/demo/login", json={"role": "client"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    clock.advance(minutes=1)
    calendar = await client.get(
        "/v1/sessions",
        params={"from": (T0 + timedelta(days=1)).isoformat(), "to": (T0 + timedelta(days=6)).isoformat()},
        headers=headers,
    )
    now = clock.now()
    free = next(
        s
        for s in calendar.json()
        if s["spots_left"] > 0
        and s["my_booking_id"] is None
        and s["my_waitlist_id"] is None
        and (s["booking_opens_at"] is None or datetime.fromisoformat(s["booking_opens_at"]) <= now)
    )
    booked = await client.post(
        "/v1/bookings", json={"session_id": free["id"]}, headers={**headers, "Idempotency-Key": str(uuid.uuid4())}
    )
    assert booked.status_code == 201, booked.text
    after = (await client.get("/internal/demo-activity", params={"since": since}, headers=jobs)).json()
    assert after["bookings"] == before["bookings"] + 1
    assert after["refresh_tokens"] == before["refresh_tokens"] + 1
    assert after["idempotency_keys"] == before["idempotency_keys"] + 1


async def test_purge_waits_for_an_outbox_batch_in_progress(client: httpx.AsyncClient, db: Database) -> None:
    """The dispatcher may still be writing a notification for one of the studio's events."""
    smoke = await helpers.register_studio(client, slug="e2e-smoke")
    async with db.tenant(smoke.id) as uow:
        await uow.emit("purchase.created", {"client_id": str(smoke.owner.user_id)})
    locked = asyncio.Event()

    async def dispatcher() -> None:
        async with db.tenant(smoke.id) as uow:
            event = await uow.one("SELECT id FROM outbox_events WHERE studio_id = :sid FOR UPDATE", {"sid": smoke.id})
            locked.set()
            await asyncio.sleep(0.3)
            await uow.execute(
                "INSERT INTO notifications (studio_id, user_id, event_id, template, subject, body_text, body_html) "
                "VALUES (:sid, :uid, :eid, 'purchase.created', 's', 'x', 'x')",
                {"sid": smoke.id, "uid": smoke.owner.user_id, "eid": event.id},
            )

    async def purge() -> int:
        await locked.wait()
        async with db.tenant(None) as uow:
            return await jobs_repository.purge_studio(uow, "e2e-smoke")

    _, purged = await asyncio.gather(dispatcher(), purge())
    assert purged == 1
    async with db.tenant(None) as uow:
        assert await studios.find_by_slug(uow, "e2e-smoke") is None


async def test_summary_compares_with_the_same_days_of_last_month(
    client: httpx.AsyncClient, db: Database, clock: FrozenClock
) -> None:
    """Audit I13: revenue and occupancy so far this month against the same stretch of the last one."""
    studio = await helpers.ready_studio(client, capacity=4)
    people = [await helpers.register_client(client, studio) for _ in range(3)]
    for p in people:
        await helpers.sell(client, studio, p)
    sid = await helpers.session(db, studio, T0 + timedelta(hours=2), capacity=4)
    for p in people:
        await helpers.book(client, p, sid)
    clock.advance(hours=3)
    await helpers.relogin(client, studio, studio.owner)
    march = (await client.get("/v1/reports/summary", headers=studio.owner.headers)).json()
    assert march["occupancy_month"] == 0.75
    assert march["revenue_prev_month_cop"] == 0 and march["occupancy_prev_month"] == 0

    clock.advance(days=31)  # 2 April, a little later in the day than the March sales
    await helpers.relogin(client, studio, studio.owner, people[0])
    await helpers.sell(client, studio, people[0])
    april = (await client.get("/v1/reports/summary", headers=studio.owner.headers)).json()
    assert april["revenue_month_cop"] == 140_000
    assert april["revenue_prev_month_cop"] == 3 * 140_000
    assert april["occupancy_prev_month"] == 0.75
    assert april["occupancy_month"] == 0
