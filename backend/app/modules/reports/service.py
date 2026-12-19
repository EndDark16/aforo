from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.clock import Clock
from app.core.db import Database
from app.core.security import Principal
from app.modules.reports import domain, repository
from app.modules.reports.schemas import (
    ClassNoShows,
    ClientNoShows,
    ExpiringLot,
    HeatCell,
    MonthRevenue,
    NoShowsOut,
    OccupancyOut,
    PackageRevenue,
    RevenueOut,
    SummaryOut,
)
from app.modules.studios import service as studios


async def occupancy(db: Database, principal: Principal, clock: Clock) -> OccupancyOut:
    now = clock.now()
    since = now - timedelta(weeks=4)
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        rows = await repository.occupancy(uow, since=since, until=now, tz=ctx.timezone)
    cells = domain.heatmap_cells([(r.weekday, r.hour, float(r.avg_occupancy), int(r.sessions)) for r in rows])
    return OccupancyOut(since=since, until=now, cells=[HeatCell.model_validate(c) for c in cells])


async def revenue(db: Database, principal: Principal, clock: Clock) -> RevenueOut:
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        today = now.astimezone(ZoneInfo(ctx.timezone)).date()
        start_12 = datetime.combine(domain.months_ago_start(today, 11), time(0), tzinfo=ZoneInfo(ctx.timezone))
        start_month = datetime.combine(domain.month_start(today), time(0), tzinfo=ZoneInfo(ctx.timezone))
        months = await repository.revenue_by_month(uow, since=start_12, tz=ctx.timezone)
        packages = await repository.revenue_by_package(uow, since=start_month)
    totals = {r.month: int(r.amount) for r in months}
    filled = domain.fill_months(domain.last_months(today, 12), totals)
    return RevenueOut(
        months=[MonthRevenue.model_validate(m) for m in filled],
        current_month_by_package=[
            PackageRevenue(package_id=r.package_id, name=r.name, sales=int(r.sales), amount_cop=int(r.amount_cop))
            for r in packages
        ],
    )


async def no_shows(db: Database, principal: Principal, clock: Clock) -> NoShowsOut:
    since = clock.now() - timedelta(days=30)
    async with db.tenant(principal.studio_id) as uow:
        by_client = await repository.no_shows_by_client(uow, since=since)
        by_class = await repository.no_shows_by_class(uow, since=since)
    return NoShowsOut(
        since=since,
        by_client=[
            ClientNoShows(
                client_id=r.client_id, full_name=r.full_name, no_shows=int(r.no_shows), blocked_until=r.blocked_until
            )
            for r in by_client
        ],
        by_class=[
            ClassNoShows(class_type_id=r.class_type_id, name=r.name, no_shows=int(r.no_shows), total=int(r.total))
            for r in by_class
        ],
    )


async def expiring(db: Database, principal: Principal, clock: Clock) -> list[ExpiringLot]:
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        rows = await repository.expiring_lots(uow, now=now, until=now + timedelta(days=7))
    return [ExpiringLot.model_validate(r._mapping) for r in rows]


async def summary(db: Database, principal: Principal, clock: Clock) -> SummaryOut:
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        ctx = await studios.current(uow)
        tz = ZoneInfo(ctx.timezone)
        today = now.astimezone(tz).date()
        day_start = datetime.combine(today, time(0), tzinfo=tz)
        month_start = datetime.combine(domain.month_start(today), time(0), tzinfo=tz)
        prev_start = datetime.combine(domain.months_ago_start(today, 1), time(0), tzinfo=tz)
        row = await repository.summary(
            uow,
            now=now,
            week_ago=now - timedelta(days=7),
            day_start=day_start,
            day_end=day_start + timedelta(days=1),
            month_start=month_start,
            prev_start=prev_start,
            # The same stretch of the previous month, never past its end.
            prev_end=min(prev_start + (now - month_start), month_start),
            since_30=now - timedelta(days=30),
        )
    return SummaryOut(
        clients_total=int(row.clients_total),
        clients_with_credits=int(row.clients_with_credits),
        sessions_today=int(row.sessions_today),
        bookings_today=int(row.bookings_today),
        occupancy_7d=round(float(row.occupancy_7d), 4),
        revenue_month_cop=int(row.revenue_month),
        sales_month=int(row.sales_month),
        revenue_prev_month_cop=int(row.revenue_prev_month),
        occupancy_month=round(float(row.occupancy_month), 4),
        occupancy_prev_month=round(float(row.occupancy_prev_month), 4),
        no_shows_30d=int(row.no_shows_30d),
        waitlist_active=int(row.waitlist_active),
    )
