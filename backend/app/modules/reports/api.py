from __future__ import annotations

from fastapi import APIRouter

from app.core.http import errors
from app.core.tenancy import ClockDep, DbDep, OwnerDep
from app.modules.reports import service
from app.modules.reports.schemas import ExpiringLot, NoShowsOut, OccupancyOut, RevenueOut, SummaryOut

router = APIRouter(prefix="/v1/reports", tags=["reports"], responses=errors("FORBIDDEN"))


@router.get("/occupancy", response_model=OccupancyOut, summary="Average occupancy by weekday x hour (4 weeks)")
async def occupancy(db: DbDep, clock: ClockDep, principal: OwnerDep) -> OccupancyOut:
    return await service.occupancy(db, principal, clock)


@router.get("/revenue", response_model=RevenueOut, summary="Revenue per month (12) and this month per package")
async def revenue(db: DbDep, clock: ClockDep, principal: OwnerDep) -> RevenueOut:
    return await service.revenue(db, principal, clock)


@router.get("/no-shows", response_model=NoShowsOut, summary="No-shows of the last 30 days")
async def no_shows(db: DbDep, clock: ClockDep, principal: OwnerDep) -> NoShowsOut:
    return await service.no_shows(db, principal, clock)


@router.get("/expiring-credits", response_model=list[ExpiringLot], summary="Credits expiring in 7 days")
async def expiring(db: DbDep, clock: ClockDep, principal: OwnerDep) -> list[ExpiringLot]:
    return await service.expiring(db, principal, clock)


@router.get("/summary", response_model=SummaryOut, summary="Dashboard figures")
async def summary(db: DbDep, clock: ClockDep, principal: OwnerDep) -> SummaryOut:
    return await service.summary(db, principal, clock)
