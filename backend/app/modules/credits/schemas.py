from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PaymentMethod = Literal["cash", "transfer", "nequi", "other"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PackageIn(_Strict):
    name: str = Field(min_length=2, max_length=80, examples=["8 clases"])
    credits: int = Field(gt=0, le=500, examples=[8])
    validity_days: int = Field(gt=0, le=730, examples=[30])
    price_cop: int = Field(ge=0, le=100_000_000, examples=[140000])


class PackagePatch(_Strict):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    credits: int | None = Field(default=None, gt=0, le=500)
    validity_days: int | None = Field(default=None, gt=0, le=730)
    price_cop: int | None = Field(default=None, ge=0, le=100_000_000)
    active: bool | None = None


class PackageOut(BaseModel):
    id: uuid.UUID
    name: str
    credits: int
    validity_days: int
    price_cop: int
    active: bool


class PurchaseIn(_Strict):
    client_id: uuid.UUID
    package_id: uuid.UUID
    method: PaymentMethod
    note: str | None = Field(default=None, max_length=500)


class LotOut(BaseModel):
    id: uuid.UUID
    granted: int
    remaining: int
    expires_at: datetime
    created_at: datetime
    expired: bool
    package_name: str | None = None
    purchased_at: datetime | None = None


class PurchaseOut(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    package_id: uuid.UUID
    amount_cop: int
    method: PaymentMethod
    sold_by: uuid.UUID
    note: str | None
    created_at: datetime
    lot: LotOut | None = None
    package_name: str | None = None
    credits: int | None = None
    client_name: str | None = None
    seller_name: str | None = None


class LedgerEntryOut(BaseModel):
    id: uuid.UUID
    lot_id: uuid.UUID
    delta: int
    reason: str
    booking_id: uuid.UUID | None
    note: str | None
    created_at: datetime
    class_name: str | None = None
    session_starts_at: datetime | None = None


class CreditsOut(BaseModel):
    available: int
    lots: list[LotOut]
