from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.studios.schemas import MemberOut

Password = Field(min_length=10, max_length=128)
Slug = Field(pattern=r"^[a-z0-9-]{3,40}$", examples=["pulso-demo"])


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OwnerIn(_Strict):
    full_name: str = Field(min_length=2, max_length=120, examples=["Laura Gómez"])
    email: EmailStr = Field(max_length=254, examples=["laura@example.com"])
    password: str = Password
    phone: str | None = Field(default=None, max_length=30)


class RegisterStudioIn(_Strict):
    studio_name: str = Field(min_length=2, max_length=120, examples=["Pulso Studio"])
    studio_slug: str = Slug
    timezone: str = Field(default="America/Bogota", max_length=64)
    owner: OwnerIn


class RegisterClientIn(_Strict):
    studio_slug: str = Slug
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr = Field(max_length=254)
    password: str = Password
    phone: str | None = Field(default=None, max_length=30)
    accept_privacy: Literal[True] = Field(
        description="Authorisation to process personal data (Colombian Law 1581 of 2012)"
    )


class LoginIn(_Strict):
    studio_slug: str = Slug
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(_Strict):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Password


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None


class StudioBrief(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    timezone: str


class AuthSessionOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - OAuth token type, not a secret
    expires_in: int
    role: str
    must_change_password: bool
    user: UserOut
    studio: StudioBrief


class MeOut(BaseModel):
    user: UserOut
    studio: StudioBrief
    role: str
    must_change_password: bool
    blocked_until: datetime | None
    credits_available: int
    is_demo: bool
    # The studio rules a client is told about when booking or joining a waitlist (audit I9, I10).
    cancel_cutoff_hours: int = 6
    offer_ttl_minutes: int = 30


class CoachCreateIn(_Strict):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr = Field(max_length=254)
    phone: str | None = Field(default=None, max_length=30)


class CoachCreatedOut(BaseModel):
    coach: MemberOut
    temporary_password: str = Field(description="Shown only once; the coach must change it")


class CoachPatch(_Strict):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    active: bool | None = None


class PasswordResetOut(BaseModel):
    temporary_password: str = Field(description="Shown only once; the person must change it on sign-in")


class ClientCreateIn(_Strict):
    """A client signed up at the front desk (audit I7)."""

    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr = Field(max_length=254)
    phone: str | None = Field(default=None, max_length=30)
    privacy_confirmed_by_staff: Literal[True] = Field(
        description="Staff confirm the client authorised the processing of their data (Law 1581 of 2012)"
    )


class ClientCreatedOut(BaseModel):
    client: MemberOut
    temporary_password: str = Field(
        description="Shown only once; empty when the person already had an Aforo account and keeps its password"
    )
