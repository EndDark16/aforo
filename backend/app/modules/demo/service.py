"""Demo tenant: deterministic seed built through the real services, reset and one-click login.

Using the real use cases (instead of INSERTs) guarantees the seeded ledger balances and that
every invariant the tests check also holds for the demo data.
"""

from __future__ import annotations

import heapq
import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.core.clock import Clock, FrozenClock
from app.core.db import Database, UnitOfWork
from app.core.errors import AppError, not_found
from app.core.logging import get_logger
from app.core.security import Principal
from app.modules.attendance import service as attendance
from app.modules.attendance.domain import AttendanceMark, block_until_after_no_show, no_show_window_start
from app.modules.bookings import service as bookings
from app.modules.catalog import service as catalog
from app.modules.catalog.domain import MAX_GENERATE_WEEKS
from app.modules.catalog.schemas import ClassTypeIn, SessionOut, TemplateIn
from app.modules.credits import service as credits
from app.modules.credits.domain import lot_expires_at
from app.modules.credits.schemas import PackageIn, PurchaseIn
from app.modules.demo import repository
from app.modules.demo.domain import (
    BOOKING_HOURS,
    CLASS_TYPES,
    COACHES,
    DEMO_PASSWORD,
    DEMO_SLUG,
    DEMO_STUDIO_NAME,
    OPENED_DAYS_AGO,
    OWNER,
    PACKAGES,
    RECENT_DAYS,
    RECEPTION_HOURS,
    SLOTS,
    WEEKDAYS,
    ClientProfile,
    DemoRole,
    booking_moment,
    build_profiles,
    class_for_slot,
    demo_email_for,
    latest_within,
    moment_between,
    sale_moment,
)
from app.modules.identity import service as identity
from app.modules.identity.schemas import CoachCreateIn, OwnerIn, RegisterClientIn, RegisterStudioIn
from app.modules.identity.service import IssuedSession
from app.modules.studios import service as studios
from app.modules.studios.domain import StudioPolicies
from app.modules.waitlist import service as waitlist

log = get_logger(__name__)

# Session-level advisory lock that serializes resets across requests and instances. A reset takes
# minutes against a remote database; a second one purging the tenant mid-seed corrupted both.
RESET_LOCK_KEY = 4_101_702_017
_TZ = ZoneInfo("America/Bogota")
FUTURE_WEEKS = 2
_POLICIES = StudioPolicies()
_METHODS = ("cash", "transfer", "nequi", "nequi", "nequi", "other")


@dataclass(slots=True)
class _Lot:
    id: uuid.UUID
    granted: int
    remaining: int
    expires_at: datetime
    created_at: datetime


@dataclass(slots=True)
class _Client:
    """A demo client and what the bulk history knows about them."""

    principal: Principal
    profile: ClientProfile
    joined_at: datetime
    left_at: datetime | None
    lots: list[_Lot] = field(default_factory=list)
    no_shows: list[datetime] = field(default_factory=list)
    blocked_until: datetime | None = None

    @property
    def user_id(self) -> uuid.UUID:
        return self.principal.user_id

    def comes_to(self, starts_at: datetime, hour: int, rng: random.Random) -> bool:
        if starts_at <= self.joined_at or (self.left_at is not None and starts_at >= self.left_at):
            return False
        if hour not in self.profile.hours:
            return False
        weekly_slots = len(self.profile.hours) * len(WEEKDAYS)
        return rng.random() < self.profile.weekly / weekly_slots


def _local_moment(days_ago: int, now: datetime, hour: int, minute: int = 0) -> datetime:
    day = now.astimezone(_TZ).date() - timedelta(days=days_ago)
    return datetime.combine(day, time(hour, minute), _TZ)


class _Seeder:
    """Six months of history: five simulated in bulk (consistent ledger), the last one through the services."""

    def __init__(self, db: Database, now: datetime, secret: str) -> None:
        self.now = now
        self.clock = FrozenClock(now)
        # Audit rows written through this view carry the simulated time, not the database clock.
        self.db = db.with_clock(self.clock)
        self.secret = secret
        self.rng = random.Random(2026)
        self.opened = _local_moment(OPENED_DAYS_AGO, now, 7)
        self.boundary = _local_moment(RECENT_DAYS, now, 0)
        self.studio_id = uuid.UUID(int=0)
        self.owner: Principal | None = None
        self.coach_ids: list[uuid.UUID] = []
        self.clients: list[_Client] = []
        self.package_ids: list[uuid.UUID] = []

    # ------------------------------------------------------------ helpers

    def _owner(self) -> Principal:
        if self.owner is None:
            raise RuntimeError("create_tenant() must run first")
        return self.owner

    def _at(self, at: datetime) -> FrozenClock:
        self.clock.set(at)
        return self.clock

    def _seller(self) -> Principal:
        if self.rng.random() < 0.55:
            return self._owner()
        return Principal(user_id=self.rng.choice(self.coach_ids), studio_id=self.studio_id, role="coach")

    def _package_for(self, client: _Client) -> int:
        if client.profile.kind != "regular" or self.rng.random() > 0.15:
            return client.profile.package_index
        return self.rng.randrange(len(PACKAGES))

    async def _balance(self, client: _Client, at: datetime) -> int:
        async with self.db.tenant(self.studio_id) as uow:
            return await credits.live_balance(uow, client.user_id, at)

    async def _sell(self, client: _Client, at: datetime, package_index: int | None = None) -> None:
        index = self._package_for(client) if package_index is None else package_index
        purchase = PurchaseIn(
            client_id=client.user_id, package_id=self.package_ids[index], method=self.rng.choice(_METHODS)
        )
        self._at(at)
        async with self.db.tenant(self.studio_id) as uow:
            await credits.purchase_in_uow(uow, self._seller(), purchase, at)

    async def _book(self, client: _Client, session_id: uuid.UUID, at: datetime) -> uuid.UUID | None:
        if await self._balance(client, at) == 0:
            sale_at = sale_moment(at, not_before=max(client.joined_at, self.boundary), tz=_TZ, rng=self.rng)
            await self._sell(client, sale_at)
        self._at(at)
        try:
            async with self.db.tenant(self.studio_id) as uow:
                out = await bookings.book_in_uow(uow, client.principal, session_id, at)
        except AppError as exc:
            log.debug("demo.book_skipped", code=exc.code)
            return None  # full, blocked or out of window: exactly what a real client would hit
        return out.id

    def _booking_at(self, client: _Client, starts_at: datetime, not_before: datetime) -> datetime | None:
        return booking_moment(
            starts_at, not_before=max(client.joined_at, not_before), not_after=starts_at, tz=_TZ, rng=self.rng
        )

    # ------------------------------------------------------------ tenant and catalog

    async def create_tenant(self) -> None:
        issued = await identity.register_studio(
            self.db,
            RegisterStudioIn(
                studio_name=DEMO_STUDIO_NAME,
                studio_slug=DEMO_SLUG,
                timezone="America/Bogota",
                owner=OwnerIn(full_name=OWNER.full_name, email=OWNER.email, password=DEMO_PASSWORD, phone=OWNER.phone),
            ),
            secret=self.secret,
            clock=self._at(self.opened),
        )
        self.studio_id = issued.body.studio.id
        self.owner = Principal(user_id=issued.body.user.id, studio_id=self.studio_id, role="owner")
        joined: list[tuple[uuid.UUID, datetime]] = [(self.owner.user_id, self.opened)]
        for n, coach in enumerate(COACHES):
            at = self.opened + timedelta(minutes=20 * (n + 1))
            self._at(at)
            created = await identity.create_coach(
                self.db, self.owner, CoachCreateIn(full_name=coach.full_name, email=coach.email, phone=coach.phone)
            )
            async with self.db.tenant(self.studio_id) as uow:
                await identity.set_password(uow, created.coach.user_id, DEMO_PASSWORD)
            self.coach_ids.append(created.coach.user_id)
            joined.append((created.coach.user_id, at))
        for profile in build_profiles():
            hour = self.rng.randint(RECEPTION_HOURS[0] + 1, RECEPTION_HOURS[1] - 2)
            joined_at = _local_moment(profile.joined_days_ago, self.now, hour, self.rng.randint(0, 59))
            left_at = None if profile.left_days_ago is None else _local_moment(profile.left_days_ago, self.now, 23)
            person = profile.person
            issued = await identity.register_client(
                self.db,
                RegisterClientIn(
                    studio_slug=DEMO_SLUG,
                    full_name=person.full_name,
                    email=person.email,
                    password=DEMO_PASSWORD,
                    phone=person.phone,
                    accept_privacy=True,
                ),
                secret=self.secret,
                clock=self._at(joined_at),
                is_demo=True,
            )
            principal = Principal(user_id=issued.body.user.id, studio_id=self.studio_id, role="client")
            self.clients.append(_Client(principal, profile, joined_at, left_at))
            joined.append((principal.user_id, joined_at))
        async with self.db.tenant(self.studio_id) as uow:
            await repository.mark_members_demo(uow)
            await repository.set_joined_at(uow, joined)

    async def create_catalog(self) -> None:
        owner = self._owner()
        self._at(self.opened + timedelta(hours=1))
        type_ids = []
        for spec in CLASS_TYPES:
            out = await catalog.create_type(
                self.db,
                owner,
                ClassTypeIn(
                    name=spec.name,
                    description=spec.description,
                    default_capacity=spec.capacity,
                    duration_min=spec.duration_min,
                    color=spec.color,
                ),
            )
            type_ids.append(out.id)
        for weekday in WEEKDAYS:
            for slot_index, start in enumerate(SLOTS):
                await catalog.create_template(
                    self.db,
                    owner,
                    TemplateIn(
                        class_type_id=type_ids[class_for_slot(weekday, slot_index)],
                        weekday=weekday,
                        start_time=start,
                        coach_id=self.coach_ids[(weekday + slot_index) % len(self.coach_ids)],
                    ),
                )
        for name, credit_count, validity, price in PACKAGES:
            pkg = await credits.create_package(
                self.db, owner, PackageIn(name=name, credits=credit_count, validity_days=validity, price_cop=price)
            )
            self.package_ids.append(pkg.id)
        total_weeks = OPENED_DAYS_AGO // 7 + 1 + FUTURE_WEEKS
        async with self.db.tenant(self.studio_id) as uow:
            for week in range(0, total_weeks, MAX_GENERATE_WEEKS):
                await catalog.generate_in_uow(
                    uow,
                    weeks=min(MAX_GENERATE_WEEKS, total_weeks - week),
                    now=self.now,
                    from_day_offset=7 * week - OPENED_DAYS_AGO,
                    include_past=True,
                )

    async def _sessions(self, start: datetime, end: datetime) -> list[SessionOut]:
        async with self.db.tenant(self.studio_id) as uow:
            return await catalog.list_session_outs(uow, start=start, end=end)

    # ------------------------------------------------------------ months 1-5: bulk history

    async def older_history(self) -> None:
        """Simulate the first five months in memory and write them in a few bulk statements.

        Each client books the classes at their usual hours, buys a package at the front desk when
        they run out, sometimes cancels and now and then misses a class. Ledger rows mirror exactly
        what the services write, so ``verify-ledger`` holds.
        """
        history = _BulkHistory(self.studio_id)
        for session in await self._sessions(self.opened - timedelta(days=1), self.boundary):
            self._simulate_session(history, session)
        for client in self.clients:
            for lot in client.lots:
                if lot.remaining > 0 and lot.expires_at <= self.boundary:
                    history.ledger(client.user_id, lot.id, -lot.remaining, "expire", lot.expires_at)
                    lot.remaining = 0
            history.lots_of(client.user_id, client.lots)
        async with self.db.tenant(self.studio_id) as uow:
            await history.write(uow)
            await repository.set_blocked_until(
                uow, [(c.user_id, c.blocked_until) for c in self.clients if c.blocked_until is not None]
            )

    def _live_lot(self, client: _Client, at: datetime) -> _Lot | None:
        live = [lot for lot in client.lots if lot.remaining > 0 and lot.created_at <= at < lot.expires_at]
        return min(live, key=lambda lot: (lot.expires_at, lot.created_at)) if live else None

    def _bulk_sale(self, history: _BulkHistory, client: _Client, before: datetime) -> _Lot:
        at = sale_moment(before, not_before=client.joined_at, tz=_TZ, rng=self.rng)
        index = self._package_for(client)
        _, credit_count, validity, price = PACKAGES[index]
        lot = _Lot(uuid.uuid4(), credit_count, credit_count, lot_expires_at(at, validity, "America/Bogota"), at)
        client.lots.append(lot)
        history.purchase(client.user_id, self.package_ids[index], price, self.rng.choice(_METHODS), self._seller(), lot)
        return lot

    def _simulate_session(self, history: _BulkHistory, session: SessionOut) -> None:
        hour = session.starts_at.astimezone(_TZ).hour
        wanted = [c for c in self.clients if c.comes_to(session.starts_at, hour, self.rng)]
        self.rng.shuffle(wanted)
        seats = 0
        coach = session.coach_id or self._owner().user_id
        marked_at = session.ends_at + timedelta(minutes=self.rng.randint(2, 25))
        for client in wanted:
            if seats == session.capacity:
                break
            at = self._booking_at(client, session.starts_at, self.opened)
            if at is None or (client.blocked_until is not None and client.blocked_until > at):
                continue
            lot = self._live_lot(client, at) or self._bulk_sale(history, client, at)
            lot.remaining -= 1
            booking_id = uuid.uuid4()
            history.ledger(client.user_id, lot.id, -1, "booking", at, booking_id, client.user_id)
            status, closed_at = self._outcome(client, session, at)
            if status == "cancelled" and closed_at < lot.expires_at:
                lot.remaining += 1
                history.ledger(client.user_id, lot.id, 1, "refund", closed_at, booking_id, client.user_id)
            elif status == "cancelled":  # the lot expired meanwhile: rule 5 keeps the credit gone
                history.ledger(
                    client.user_id, lot.id, 0, "refund_skipped_expired", closed_at, booking_id, client.user_id
                )
            elif status == "no_show":
                history.ledger(client.user_id, lot.id, 0, "no_show", marked_at, booking_id, coach)
                self._count_no_show(client, session.starts_at, marked_at)
            if status in ("attended", "no_show"):
                seats += 1
                closed_at = marked_at
            history.booking(booking_id, session.id, client.user_id, lot.id, status, at, closed_at)
        history.completed(session.id, seats)

    def _outcome(self, client: _Client, session: SessionOut, booked_at: datetime) -> tuple[str, datetime]:
        if client.profile.kind == "demo":
            return "attended", session.ends_at
        roll = self.rng.random()
        cutoff = session.starts_at - timedelta(hours=_POLICIES.cancel_cutoff_hours)
        if roll < 0.07:
            at = moment_between(booked_at + timedelta(minutes=10), cutoff, _TZ, BOOKING_HOURS, self.rng)
            if at is not None:
                return "cancelled", at
        elif roll < 0.10:
            late_from = max(cutoff, booked_at + timedelta(minutes=5))
            at = moment_between(late_from, session.starts_at - timedelta(minutes=20), _TZ, BOOKING_HOURS, self.rng)
            if at is not None:
                return "cancelled_late", at
        if self.rng.random() < (0.15 if client.profile.kind == "blocked" else 0.035):
            return "no_show", session.ends_at
        return "attended", session.ends_at

    def _count_no_show(self, client: _Client, starts_at: datetime, marked_at: datetime) -> None:
        client.no_shows.append(starts_at)
        window = no_show_window_start(marked_at, _POLICIES)
        count = sum(1 for at in client.no_shows if at >= window)
        until = block_until_after_no_show(no_shows_in_window=count, now=marked_at, policies=_POLICIES)
        if until is not None and (client.blocked_until is None or client.blocked_until < until):
            client.blocked_until = until

    # ------------------------------------------------------------ last month: real services

    async def recent_history(self) -> None:
        """The last month, today and the open booking window, replayed in time order through the services.

        Bookings, cancellations, attendance and the nightly expiry run as a timeline, so every
        credit is bought before it is used and the ledger reads like the real thing.
        """
        sessions = await self._sessions(self.boundary, self.now + timedelta(days=_POLICIES.booking_opens_days))
        timeline = _Timeline()
        for client in self.clients:
            if client.profile.kind == "expiring":  # bought a package when they joined and barely came since
                timeline.add(client.joined_at, "sell", client)
        full: list[SessionOut] = []
        regulars = [c for c in self.clients if c.profile.kind == "regular" and c.left_at is None]
        for index, session in enumerate(sessions):
            starts = session.starts_at
            if self.now + timedelta(hours=3) < starts < self.now + timedelta(days=4) and index % 7 == 3:
                full.append(session)  # some classes are full and have a waitlist
                self._plan_full_class(timeline, session, regulars)
                continue
            hour = starts.astimezone(_TZ).hour
            for client in self.clients:
                if client.profile.kind == "demo":
                    continue
                if not client.comes_to(starts, hour, self.rng) and not self._skips_recently(client, starts, hour):
                    continue
                at = self._booking_at(client, starts, self.boundary)
                if at is not None and at <= self.now:  # later moments: they have not booked yet
                    timeline.add(at, "book", (client, session))
            if session.ends_at + timedelta(minutes=30) < self.now:
                timeline.add(session.ends_at + timedelta(minutes=self.rng.randint(2, 25)), "mark", session)
        # Older events are settled without e-mails; only the last hour reaches the demo inbox.
        timeline.add(self.now - timedelta(hours=1), "settle", None)
        day = self.boundary
        while day < self.now:
            timeline.add(day + timedelta(hours=5), "expire", None)
            day += timedelta(days=1)
        seated: dict[uuid.UUID, list[tuple[_Client, uuid.UUID]]] = {}
        while timeline:
            at, kind, payload = timeline.pop()
            if kind == "book":
                client, session = payload
                booking_id = await self._book(client, session.id, at)
                if booking_id is None:
                    continue
                seated.setdefault(session.id, []).append((client, booking_id))
                status, cancel_at = self._outcome(client, session, at)
                if status.startswith("cancelled") and cancel_at < self.now:
                    timeline.add(cancel_at, "cancel", (client, booking_id, session.id))
            elif kind == "cancel":
                client, booking_id, session_id = payload
                await bookings.cancel(self.db, client.principal, booking_id, self._at(at))
                seated[session_id].remove((client, booking_id))
            elif kind == "settle":
                async with self.db.tenant(self.studio_id) as uow:
                    await repository.settle_pending_outbox(uow, at)
            elif kind == "sell":
                await self._sell(payload, at)
            elif kind == "waitlist":
                await self._join_waitlist(payload, at)
            elif kind == "offer":
                await self._release_one_seat(payload, seated.get(payload.id, []), at)
            elif kind == "mark":
                await self._take_attendance(payload, seated.get(payload.id, []), at)
            else:
                self._at(at)
                async with self.db.tenant(self.studio_id) as uow:
                    await credits.expire_due_lots(uow, at)
        self._at(self.now)
        await attendance.close_due_sessions(self.db, self.studio_id, self.now)
        async with self.db.tenant(self.studio_id) as uow:
            await credits.expire_due_lots(uow, self.now)

    def _skips_recently(self, client: _Client, starts_at: datetime, hour: int) -> bool:
        """The client who ends up blocked keeps booking evening classes this week and missing them."""
        return client.profile.kind == "blocked" and hour in client.profile.hours and self._lately(starts_at)

    def _lately(self, starts_at: datetime) -> bool:
        return self.now - timedelta(days=6) < starts_at < self.now

    async def _take_attendance(
        self, session: SessionOut, seated: list[tuple[_Client, uuid.UUID]], at: datetime
    ) -> None:
        recent = self._lately(session.starts_at)
        flagged = recent and any(c.profile.kind == "blocked" for c, _ in seated)
        if not seated or (self.rng.random() > 0.92 and not flagged):
            return  # sometimes the coach forgets; closing the session marks everyone as attended
        marks: dict[uuid.UUID, AttendanceMark] = {}
        for client, booking_id in seated:
            if client.profile.kind == "blocked":
                missed = recent or self.rng.random() < 0.15
            elif client.profile.kind == "demo":
                missed = False
            else:
                missed = self.rng.random() < 0.035
            marks[booking_id] = "no_show" if missed else "attended"
        coach = Principal(
            user_id=session.coach_id or self._owner().user_id,
            studio_id=self.studio_id,
            role="coach" if session.coach_id else "owner",
        )
        await attendance.mark(self.db, coach, session.id, marks, self._at(at))

    def _plan_full_class(self, timeline: _Timeline, session: SessionOut, regulars: list[_Client]) -> None:
        """Regulars fill the class over the last two days, then three people join the waitlist."""
        picked = self.rng.sample([c for c in regulars if c is not self.clients[1]], session.capacity + 4)
        for client in picked[: session.capacity + 1]:
            at = moment_between(
                self.now - timedelta(days=2), self.now - timedelta(hours=1), _TZ, BOOKING_HOURS, self.rng
            )
            if at is not None:
                timeline.add(at, "book", (client, session))
        for n, client in enumerate([self.clients[1], *picked[session.capacity + 1 :]]):
            timeline.add(self.now - timedelta(minutes=50 - 10 * n), "waitlist", (client, session))
        if not any(kind == "offer" for kind in timeline.kinds()):
            timeline.add(self.now - timedelta(minutes=10), "offer", session)

    async def _join_waitlist(self, payload: tuple[_Client, SessionOut], at: datetime) -> None:
        client, session = payload
        if await self._balance(client, at) == 0:
            await self._sell(client, latest_within(at - timedelta(minutes=5), _TZ, RECEPTION_HOURS))
        try:
            await waitlist.join(self.db, client.principal, session.id, self._at(at))
        except AppError as exc:
            log.debug("demo.waitlist_skipped", code=exc.code)

    async def _release_one_seat(
        self, session: SessionOut, seated: list[tuple[_Client, uuid.UUID]], at: datetime
    ) -> None:
        """One cancellation hands the seat to the first person in line: a live offer."""
        if seated:
            client, booking_id = seated.pop()
            await bookings.cancel(self.db, client.principal, booking_id, self._at(at))

    async def present(self) -> None:
        demo_client = self.clients[0]
        if await self._balance(demo_client, self.now) < 4:
            at = latest_within(self.now - timedelta(minutes=30), _TZ, RECEPTION_HOURS)
            await self._sell(demo_client, at, package_index=1)
        upcoming = await self._sessions(self.now + timedelta(hours=2), self.now + timedelta(days=6))
        # The demo client has a few upcoming bookings to show.
        for session in [s for s in upcoming if s.spots_left > 1][1:12:4]:
            await self._book(demo_client, session.id, self.now - timedelta(minutes=2))


class _Timeline:
    """Events of the replayed month, popped in time order."""

    def __init__(self) -> None:
        self._heap: list[tuple[datetime, int, str, Any]] = []
        self._seq = 0

    def __bool__(self) -> bool:
        return bool(self._heap)

    def add(self, at: datetime, kind: str, payload: Any) -> None:
        self._seq += 1
        heapq.heappush(self._heap, (at, self._seq, kind, payload))

    def kinds(self) -> list[str]:
        return [kind for _, _, kind, _ in self._heap]

    def pop(self) -> tuple[datetime, str, Any]:
        at, _, kind, payload = heapq.heappop(self._heap)
        return at, kind, payload


class _BulkHistory:
    """Rows of the bulk months, written with one executemany per table."""

    def __init__(self, studio_id: uuid.UUID) -> None:
        self.studio_id = studio_id
        self.purchases: list[dict[str, object]] = []
        self.lots: list[dict[str, object]] = []
        self.bookings: list[dict[str, object]] = []
        self.ledger_rows: list[dict[str, object]] = []
        self.sessions: list[dict[str, object]] = []
        self._purchase_of: dict[uuid.UUID, uuid.UUID] = {}
        self._ledger_at: list[datetime] = []

    def purchase(
        self, client_id: uuid.UUID, package_id: uuid.UUID, price: int, method: str, seller: Principal, lot: _Lot
    ) -> None:
        purchase_id = uuid.uuid4()
        self._purchase_of[lot.id] = purchase_id
        self.purchases.append(
            {
                "id": purchase_id,
                "sid": self.studio_id,
                "cid": client_id,
                "pkg": package_id,
                "amount": price,
                "method": method,
                "seller": seller.user_id,
                "at": lot.created_at,
            }
        )
        self.ledger(client_id, lot.id, lot.granted, "purchase", lot.created_at, actor=seller.user_id)

    def lots_of(self, client_id: uuid.UUID, lots: list[_Lot]) -> None:
        for lot in lots:
            self.lots.append(
                {
                    "id": lot.id,
                    "sid": self.studio_id,
                    "cid": client_id,
                    "pid": self._purchase_of[lot.id],
                    "granted": lot.granted,
                    "remaining": lot.remaining,
                    "exp": lot.expires_at,
                    "at": lot.created_at,
                }
            )

    def ledger(
        self,
        client_id: uuid.UUID,
        lot_id: uuid.UUID,
        delta: int,
        reason: str,
        at: datetime,
        booking_id: uuid.UUID | None = None,
        actor: uuid.UUID | None = None,
    ) -> None:
        self._ledger_at.append(at)
        self.ledger_rows.append(
            {
                "sid": self.studio_id,
                "cid": client_id,
                "lot": lot_id,
                "delta": delta,
                "reason": reason,
                "bid": booking_id,
                "actor": actor,
                "at": at,
            }
        )

    def booking(
        self,
        booking_id: uuid.UUID,
        session_id: uuid.UUID,
        client_id: uuid.UUID,
        lot_id: uuid.UUID,
        status: str,
        at: datetime,
        closed_at: datetime,
    ) -> None:
        self.bookings.append(
            {
                "id": booking_id,
                "sid": self.studio_id,
                "session": session_id,
                "cid": client_id,
                "lot": lot_id,
                "status": status,
                "cancelled": closed_at if status.startswith("cancelled") else None,
                "at": at,
                "updated": closed_at,
            }
        )

    def completed(self, session_id: uuid.UUID, seats: int) -> None:
        self.sessions.append({"id": session_id, "n": seats})

    async def write(self, uow: UnitOfWork) -> None:
        # The ledger's sequence follows time, as it would have if the rows were written live.
        order = sorted(range(len(self.ledger_rows)), key=self._ledger_at.__getitem__)
        self.ledger_rows = [self.ledger_rows[i] for i in order]
        await repository.bulk_history(uow, self)


async def seed(db: Database, *, now: datetime, secret: str) -> uuid.UUID:
    """Create the demo tenant from scratch. Idempotent: does nothing if it already exists."""
    async with db.tenant(None) as uow:
        existing = await studios.find_by_slug(uow, DEMO_SLUG)
        if existing is not None:
            return existing.id
    seeder = _Seeder(db, now, secret)
    await seeder.create_tenant()
    await seeder.create_catalog()
    await seeder.older_history()
    await seeder.recent_history()
    await seeder.present()
    log.info("demo.seeded", studio_id=str(seeder.studio_id))
    return seeder.studio_id


async def reset(db: Database, *, clock: Clock, secret: str) -> int:
    """Purge and re-seed the demo tenant. Refuses (409) while another reset is running."""
    async with db.engine.connect() as lock_conn:
        acquired = await lock_conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": RESET_LOCK_KEY})
        await lock_conn.commit()
        if not acquired:
            raise AppError("CONFLICT", "A demo reset is already running")
        try:
            async with db.tenant(None) as uow:
                await repository.purge_demo_studio(uow)
            await seed(db, now=clock.now(), secret=secret)
        finally:
            await lock_conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": RESET_LOCK_KEY})
            await lock_conn.commit()
    return 1


async def login(db: Database, role: DemoRole, *, secret: str, clock: Clock) -> IssuedSession:
    async with db.tenant(None) as uow:
        ref = await studios.find_by_slug(uow, DEMO_SLUG)
        if ref is None:
            raise not_found("Demo studio")
        await uow.set_studio(ref.id)
        user_id = await repository.demo_user_id(uow, demo_email_for(role))
    if user_id is None:
        raise not_found("Demo user")
    return await identity.login_as(db, studio_id=ref.id, user_id=user_id, secret=secret, clock=clock)
