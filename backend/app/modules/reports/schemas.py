from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class HeatCell(BaseModel):
    weekday: int
    hour: int
    occupancy: float
    sessions: int


class OccupancyOut(BaseModel):
    since: datetime
    until: datetime
    cells: list[HeatCell]


class MonthRevenue(BaseModel):
    month: str
    amount_cop: int


class PackageRevenue(BaseModel):
    package_id: uuid.UUID
    name: str
    sales: int
    amount_cop: int


class RevenueOut(BaseModel):
    months: list[MonthRevenue]
    current_month_by_package: list[PackageRevenue]


class ClientNoShows(BaseModel):
    client_id: uuid.UUID
    full_name: str
    no_shows: int
    blocked_until: datetime | None


class ClassNoShows(BaseModel):
    class_type_id: uuid.UUID
    name: str
    no_shows: int
    total: int


class NoShowsOut(BaseModel):
    since: datetime
    by_client: list[ClientNoShows]
    by_class: list[ClassNoShows]


class ExpiringLot(BaseModel):
    lot_id: uuid.UUID
    client_id: uuid.UUID
    full_name: str
    phone: str | None
    remaining: int
    expires_at: datetime


class SummaryOut(BaseModel):
    clients_total: int
    clients_with_credits: int
    sessions_today: int
    bookings_today: int
    occupancy_7d: float
    revenue_month_cop: int
    sales_month: int
    no_shows_30d: int
    waitlist_active: int
