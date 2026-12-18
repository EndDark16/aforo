"""Demo tenant: deterministic seed built through the real services, reset and one-click login.

Using the real use cases (instead of INSERTs) guarantees the seeded ledger balances and that
every invariant the tests check also holds for the demo data.
"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.core.clock import Clock, FrozenClock
from app.core.db import Database
from app.core.errors import AppError, not_found
from app.core.logging import get_logger
from app.core.security import Principal
from app.modules.attendance import service as attendance
from app.modules.attendance.domain import AttendanceMark
from app.modules.bookings import service as bookings
from app.modules.catalog import service as catalog
from app.modules.catalog.schemas import ClassTypeIn, TemplateIn
from app.modules.credits import service as credits
from app.modules.credits.schemas import PackageIn, PurchaseIn
from app.modules.demo import repository
from app.modules.demo.domain import (
    CLASS_TYPES,
    CLIENTS,
    COACHES,
    DEMO_PASSWORD,
    DEMO_SLUG,
    DEMO_STUDIO_NAME,
    OWNER,
    PACKAGES,
    SLOTS,
    WEEKDAYS,
    DemoRole,
    class_for_slot,
    demo_email_for,
)
from app.modules.identity import service as identity
from app.modules.identity.schemas import CoachCreateIn, OwnerIn, RegisterClientIn, RegisterStudioIn
from app.modules.identity.service import IssuedSession
from app.modules.studios import service as studios
from app.modules.waitlist import service as waitlist

log = get_logger(__name__)

# Session-level advisory lock that serializes resets across requests and instances. A reset takes
# minutes against a remote database; a second one purging the tenant mid-seed corrupted both.
RESET_LOCK_KEY = 4_101_702_017
HISTORY_DAYS = 28
_TZ = ZoneInfo("America/Bogota")
FUTURE_WEEKS = 2


class _Seeder:
    def __init__(self, db: Database, now: datetime, secret: str) -> None:
        self.db = db
        self.now = now
        self.clock = FrozenClock(now)
        self.secret = secret
        self.rng = random.Random(2026)
        self.studio_id = uuid.UUID(int=0)
        self.owner: Principal | None = None
        self.coach_ids: list[uuid.UUID] = []
        self.clients: list[Principal] = []
        self.package_ids: list[uuid.UUID] = []
        self.blocked: set[uuid.UUID] = set()

    # ------------------------------------------------------------ helpers

    def _owner(self) -> Principal:
        if self.owner is None:
            raise RuntimeError("create_tenant() must run first")
        return self.owner

    async def _balance(self, client: Principal, at: datetime) -> int:
        async with self.db.tenant(self.studio_id) as uow:
            return await credits.live_balance(uow, client.user_id, at)

    async def _sell(self, client: Principal, at: datetime, package_index: int | None = None) -> None:
        index = self.rng.choice((0, 1, 1, 2)) if package_index is None else package_index
        seller = (
            self._owner()
            if self.rng.random() < 0.5
            else Principal(user_id=self.rng.choice(self.coach_ids), studio_id=self.studio_id, role="coach")
        )
        method = self.rng.choice(("cash", "transfer", "nequi", "nequi", "other"))
        async with self.db.tenant(self.studio_id) as uow:
            await credits.purchase_in_uow(
                uow, seller, PurchaseIn(client_id=client.user_id, package_id=self.package_ids[index], method=method), at
            )

    async def _book(self, client: Principal, session_id: uuid.UUID, at: datetime) -> uuid.UUID | None:
        if await self._balance(client, at) == 0:
            await self._sell(client, at - timedelta(minutes=5))
        try:
            async with self.db.tenant(self.studio_id) as uow:
                out = await bookings.book_in_uow(uow, client, session_id, at)
        except AppError as exc:
            log.debug("demo.book_skipped", code=exc.code)
            return None  # full, blocked or out of window: exactly what a real client would hit
        return out.id

    # ------------------------------------------------------------ steps

    async def create_tenant(self) -> None:
        self.clock.set(self.now - timedelta(days=HISTORY_DAYS + 3))
        issued = await identity.register_studio(
            self.db,
            RegisterStudioIn(
                studio_name=DEMO_STUDIO_NAME,
                studio_slug=DEMO_SLUG,
                timezone="America/Bogota",
                owner=OwnerIn(full_name=OWNER.full_name, email=OWNER.email, password=DEMO_PASSWORD, phone=OWNER.phone),
            ),
            secret=self.secret,
            clock=self.clock,
        )
        self.studio_id = issued.body.studio.id
        self.owner = Principal(user_id=issued.body.user.id, studio_id=self.studio_id, role="owner")
        for coach in COACHES:
            created = await identity.create_coach(
                self.db, self.owner, CoachCreateIn(full_name=coach.full_name, email=coach.email, phone=coach.phone)
            )
            async with self.db.tenant(self.studio_id) as uow:
                await identity.set_password(uow, created.coach.user_id, DEMO_PASSWORD)
            self.coach_ids.append(created.coach.user_id)
        for person in CLIENTS:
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
                clock=self.clock,
                is_demo=True,
            )
            self.clients.append(Principal(user_id=issued.body.user.id, studio_id=self.studio_id, role="client"))
        async with self.db.tenant(self.studio_id) as uow:
            await repository.mark_members_demo(uow)

    async def create_catalog(self) -> None:
        owner = self._owner()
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
        async with self.db.tenant(self.studio_id) as uow:
            await catalog.generate_in_uow(
                uow,
                weeks=(HISTORY_DAYS // 7) + FUTURE_WEEKS,
                now=self.now,
                from_day_offset=-HISTORY_DAYS,
                include_past=True,
            )

    async def initial_sales(self) -> None:
        start = self.now - timedelta(days=HISTORY_DAYS + 2)
        for i, client in enumerate(self.clients):
            await self._sell(client, start + timedelta(minutes=17 * i))

    async def history(self) -> None:
        owner = self._owner()
        async with self.db.tenant(self.studio_id) as uow:
            past = await catalog.list_session_outs(
                uow, start=self.now - timedelta(days=HISTORY_DAYS + 1), end=self.now - timedelta(hours=3)
            )
        for session in past:
            # Evening classes are popular; midday is quieter. That shapes the heat map.
            hour = session.starts_at.astimezone(_TZ).hour
            demand = {6: 0.75, 7: 0.7, 12: 0.45, 18: 0.95, 19: 0.85}.get(hour, 0.6)
            wanted = min(len(self.clients), round(session.capacity * demand * self.rng.uniform(0.7, 1.25)))
            chosen = self.rng.sample(self.clients, wanted)
            booked: list[tuple[Principal, uuid.UUID]] = []
            for client in chosen:
                bid = await self._book(
                    client, session.id, session.starts_at - timedelta(hours=self.rng.randint(20, 40))
                )
                if bid is not None:
                    booked.append((client, bid))
            for client, bid in list(booked):
                roll = self.rng.random()
                if client.user_id == self.clients[0].user_id:
                    continue
                if roll < 0.08:
                    await bookings.cancel(self.db, client, bid, FrozenClock(session.starts_at - timedelta(hours=10)))
                    booked.remove((client, bid))
                elif roll < 0.12:
                    await bookings.cancel(self.db, client, bid, FrozenClock(session.starts_at - timedelta(hours=2)))
                    booked.remove((client, bid))
            if booked and self.rng.random() < 0.7:
                marks: dict[uuid.UUID, AttendanceMark] = {}
                for client, bid in booked:
                    no_show = self.rng.random() < 0.04 and client.user_id != self.clients[0].user_id
                    marks[bid] = "no_show" if no_show else "attended"
                coach = Principal(
                    user_id=session.coach_id or owner.user_id,
                    studio_id=self.studio_id,
                    role="coach" if session.coach_id else "owner",
                )
                await attendance.mark(
                    self.db, coach, session.id, marks, FrozenClock(session.starts_at + timedelta(minutes=50))
                )
        await attendance.close_due_sessions(self.db, self.studio_id, self.now)
        async with self.db.tenant(self.studio_id) as uow:
            await credits.expire_due_lots(uow, self.now)

    async def present(self) -> None:
        demo_client = self.clients[0]
        if await self._balance(demo_client, self.now) < 4:
            await self._sell(demo_client, self.now - timedelta(minutes=30), package_index=1)
        async with self.db.tenant(self.studio_id) as uow:
            await repository.settle_pending_outbox(uow, self.now)
            upcoming = await catalog.list_session_outs(
                uow, start=self.now + timedelta(hours=2), end=self.now + timedelta(days=6)
            )
        async with self.db.tenant(self.studio_id) as uow:
            active = []
            for c in self.clients[2:]:
                member = await studios.get_membership(uow, c.user_id)
                if member is not None and (member.blocked_until is None or member.blocked_until <= self.now):
                    active.append(c)
        offer_made = False
        for index, session in enumerate(upcoming):
            hour = session.starts_at.astimezone(_TZ).hour
            full = index % 7 == 3  # some classes are full and have a waitlist
            pool = active
            if full:
                chosen = self.rng.sample(pool, min(session.capacity, len(pool)))
            else:
                ratio = 0.7 if hour in (18, 19) else 0.35
                wanted = round(session.capacity * ratio * self.rng.uniform(0.8, 1.1))
                chosen = self.rng.sample(pool, min(wanted, len(pool)))
            booked: list[tuple[Principal, uuid.UUID]] = []
            for client in chosen:
                bid = await self._book(client, session.id, self.now - timedelta(minutes=self.rng.randint(30, 600)))
                if bid is not None:
                    booked.append((client, bid))
            if not full:
                continue
            waiting = 0
            for client in [c for c in pool if c not in chosen] + [self.clients[1]]:
                if waiting == 3:
                    break
                if await self._balance(client, self.now) == 0:
                    await self._sell(client, self.now - timedelta(minutes=20))
                try:
                    await waitlist.join(self.db, client, session.id, FrozenClock(self.now - timedelta(minutes=15)))
                except AppError:
                    continue
                waiting += 1
            if waiting and booked and not offer_made:
                # One cancellation hands the seat to the first person in line: a live offer.
                client, bid = booked[0]
                await bookings.cancel(self.db, client, bid, FrozenClock(self.now - timedelta(minutes=10)))
                offer_made = True
        # The demo client has a few upcoming bookings to show.
        for session in upcoming[1:12:4]:
            await self._book(demo_client, session.id, self.now - timedelta(minutes=2))


async def seed(db: Database, *, now: datetime, secret: str) -> uuid.UUID:
    """Create the demo tenant from scratch. Idempotent: does nothing if it already exists."""
    async with db.tenant(None) as uow:
        existing = await studios.find_by_slug(uow, DEMO_SLUG)
        if existing is not None:
            return existing.id
    seeder = _Seeder(db, now, secret)
    await seeder.create_tenant()
    await seeder.create_catalog()
    await seeder.initial_sales()
    await seeder.history()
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
