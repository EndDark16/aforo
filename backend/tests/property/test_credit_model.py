"""Property-based tests: a pure model of lots/bookings, and random API sequences against Postgres."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from app.core.db import Database
from app.modules.bookings import domain as bdomain
from app.modules.bookings.domain import BookingStatus
from app.modules.credits.domain import LotView, live_balance, pick_lot
from app.modules.studios.domain import StudioPolicies
from tests import helpers
from tests.conftest import T0

NOW0 = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)
POLICIES = StudioPolicies()


class CreditsMachine(RuleBasedStateMachine):
    """Drives the pure domain functions the way the services do and checks rules 1-6 and 12."""

    def __init__(self) -> None:
        super().__init__()
        self.now = NOW0
        self.lots: dict[uuid.UUID, LotView] = {}
        self.ledger: list[tuple[uuid.UUID, int]] = []
        self.capacity = 3
        self.booked: dict[uuid.UUID, uuid.UUID] = {}  # booking -> lot
        self.class_starts = NOW0 + timedelta(days=2)

    def _set(self, lot_id: uuid.UUID, remaining: int) -> None:
        old = self.lots[lot_id]
        self.lots[lot_id] = LotView(old.id, remaining, old.expires_at, old.created_at)

    @rule(credits=st.integers(1, 12), days=st.integers(1, 45))
    def purchase(self, credits: int, days: int) -> None:
        lot = LotView(uuid.uuid4(), credits, self.now + timedelta(days=days), self.now)
        self.lots[lot.id] = lot
        self.ledger.append((lot.id, credits))

    @rule()
    def book(self) -> None:
        lot = pick_lot(list(self.lots.values()), self.now)
        bookable = bdomain.is_within_booking_window(self.class_starts, self.now, POLICIES)
        if len(self.booked) >= self.capacity or lot is None or not bookable:
            return
        expected = min(
            (x for x in self.lots.values() if x.remaining > 0 and x.expires_at > self.now),
            key=lambda x: (x.expires_at, x.created_at),
        )
        assert lot == expected  # rule 3: FIFO by expiry
        self._set(lot.id, lot.remaining - 1)
        self.ledger.append((lot.id, -1))
        self.booked[uuid.uuid4()] = lot.id

    @precondition(lambda self: bool(self.booked))
    @rule(index=st.integers(0, 50))
    def cancel(self, index: int) -> None:
        booking_id = list(self.booked)[index % len(self.booked)]
        lot_id = self.booked.pop(booking_id)
        status = bdomain.cancellation_status(self.class_starts, self.now, POLICIES)
        lot = self.lots[lot_id]
        if status is BookingStatus.CANCELLED and lot.expires_at > self.now:
            self._set(lot_id, lot.remaining + 1)  # rule 5: refund to the same lot
            self.ledger.append((lot_id, 1))
        else:
            assert status in (BookingStatus.CANCELLED, BookingStatus.CANCELLED_LATE)

    @rule(hours=st.integers(1, 30))
    def time_passes(self, hours: int) -> None:
        self.now += timedelta(hours=hours)

    @rule()
    def expire_lots(self) -> None:
        for lot in list(self.lots.values()):
            if lot.remaining > 0 and lot.expires_at <= self.now:
                self.ledger.append((lot.id, -lot.remaining))
                self._set(lot.id, 0)

    @invariant()
    def capacity_never_exceeded(self) -> None:
        assert len(self.booked) <= self.capacity  # rule 1

    @invariant()
    def lots_never_negative(self) -> None:
        assert all(lot.remaining >= 0 for lot in self.lots.values())  # rule 4

    @invariant()
    def ledger_matches_lots(self) -> None:
        for lot_id, lot in self.lots.items():  # rule 12
            assert sum(d for lid, d in self.ledger if lid == lot_id) == lot.remaining
        assert live_balance(list(self.lots.values()), self.now) <= sum(x.remaining for x in self.lots.values())


TestCreditsMachine = CreditsMachine.TestCase
TestCreditsMachine.settings = settings(max_examples=150, stateful_step_count=40, deadline=None)


OPS = st.lists(
    st.tuples(st.sampled_from(["book", "cancel", "sell", "wait", "join"]), st.integers(0, 7), st.integers(0, 2)),
    min_size=5,
    max_size=25,
)


@settings(max_examples=12, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(ops=OPS)
async def test_random_api_sequences_keep_invariants(
    client: httpx.AsyncClient, db: Database, app: Any, ops: list[tuple[str, int, int]]
) -> None:
    """Random interleavings of real API calls never break capacity, the ledger or seat accounting."""
    app.state.auth_limiter.reset()
    studio = await helpers.ready_studio(client, capacity=2)
    people = []
    for _ in range(4):
        app.state.auth_limiter.reset()
        people.append(await helpers.register_client(client, studio))
    sids = [await helpers.session(db, studio, T0 + timedelta(hours=h), capacity=2) for h in (5, 30, 60)]
    bookings: list[tuple[helpers.Actor, str]] = []
    for op, who, which in ops:
        person, sid = people[who % len(people)], sids[which]
        if op == "sell":
            await helpers.sell(client, studio, person)
        elif op == "book":
            response = await helpers.book(client, person, sid)
            if response.status_code == 201:
                bookings.append((person, response.json()["id"]))
            else:
                assert response.status_code in (403, 409), response.text
        elif op == "cancel" and bookings:
            actor, bid = bookings.pop(who % len(bookings))
            response = await client.post(f"/v1/bookings/{bid}/cancel", headers=actor.headers)
            assert response.status_code in (200, 409)
        elif op == "join":
            response = await client.post(f"/v1/sessions/{sid}/waitlist", headers=person.headers)
            assert response.status_code in (201, 403, 409)
        elif op == "wait":
            app.state.clock.advance(hours=1)
            app.state.auth_limiter.reset()
            app.state.login_lockout.reset()
            await helpers.relogin(client, studio, studio.owner, *people)
    app.state.clock.set(T0)
    async with db.tenant(studio.id) as uow:
        bad = await uow.all(
            "SELECT s.id FROM class_sessions s WHERE s.booked_count > s.capacity OR s.booked_count <> "
            "(SELECT count(*) FROM bookings b WHERE b.session_id = s.id AND b.status = 'confirmed') + "
            "(SELECT count(*) FROM waitlist_entries w WHERE w.session_id = s.id AND w.status = 'offered')"
        )
        negative = await uow.scalar("SELECT count(*) FROM credit_lots WHERE remaining < 0")
    assert bad == [] and negative == 0
    assert await helpers.ledger_balanced(db, studio.id)
