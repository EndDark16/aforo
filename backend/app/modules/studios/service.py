"""Studio use cases and the in-transaction helpers other modules call."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.core.db import Database, UnitOfWork
from app.core.errors import AppError, not_found
from app.core.pagination import Page, clamp_limit, decode_cursor, encode_cursor
from app.core.security import Principal
from app.modules.audit import service as audit
from app.modules.studios import repository
from app.modules.studios.domain import StudioPolicies, is_valid_timezone, load_policies
from app.modules.studios.schemas import MemberOut, PublicStudioOut, StudioOut, StudioPatch


@dataclass(frozen=True, slots=True)
class StudioContext:
    id: uuid.UUID
    name: str
    slug: str
    timezone: str
    policies: StudioPolicies
    active: bool


@dataclass(frozen=True, slots=True)
class StudioRef:
    id: uuid.UUID
    name: str
    timezone: str
    active: bool


@dataclass(frozen=True, slots=True)
class Membership:
    user_id: uuid.UUID
    role: str
    active: bool
    blocked_until: datetime | None
    is_demo: bool


def _ctx(row: Any) -> StudioContext:
    return StudioContext(
        id=row.id,
        name=row.name,
        slug=row.slug,
        timezone=row.timezone,
        policies=load_policies(row.policies),
        active=row.active,
    )


def _membership(row: Any) -> Membership:
    return Membership(
        user_id=row.user_id,
        role=row.role,
        active=row.active,
        blocked_until=row.blocked_until,
        is_demo=row.is_demo,
    )


# ---------------------------------------------------------------- in-transaction helpers


async def find_by_slug(uow: UnitOfWork, slug: str) -> StudioRef | None:
    row = await repository.find_by_slug(uow, slug)
    if row is None:
        return None
    return StudioRef(id=row.id, name=row.name, timezone=row.timezone, active=row.active)


async def current(uow: UnitOfWork) -> StudioContext:
    row = await repository.get_current(uow)
    if row is None:
        raise not_found("Studio")
    return _ctx(row)


async def create(uow: UnitOfWork, *, studio_id: uuid.UUID, name: str, slug: str, timezone: str) -> StudioContext:
    if not is_valid_timezone(timezone):
        raise AppError("VALIDATION_ERROR", "Unknown timezone")
    await uow.set_studio(studio_id)
    row = await repository.insert(
        uow,
        studio_id=studio_id,
        name=name,
        slug=slug,
        timezone=timezone,
        policies=StudioPolicies().model_dump(),
    )
    return _ctx(row)


async def get_membership(uow: UnitOfWork, user_id: uuid.UUID) -> Membership | None:
    row = await repository.get_member(uow, user_id)
    return None if row is None else _membership(row)


async def lock_membership(uow: UnitOfWork, user_id: uuid.UUID) -> Membership | None:
    row = await repository.lock_member(uow, user_id)
    return None if row is None else _membership(row)


async def add_member(uow: UnitOfWork, *, user_id: uuid.UUID, role: str, is_demo: bool = False) -> Membership:
    return _membership(await repository.insert_member(uow, user_id=user_id, role=role, is_demo=is_demo))


async def require_client(uow: UnitOfWork, client_id: uuid.UUID) -> Membership:
    """An active client of the current studio, or 404 (never reveals other tenants)."""
    member = await get_membership(uow, client_id)
    if member is None or member.role != "client" or not member.active:
        raise not_found("Client")
    return member


async def require_staff(uow: UnitOfWork, user_id: uuid.UUID) -> Membership:
    member = await get_membership(uow, user_id)
    if member is None or member.role not in ("owner", "coach") or not member.active:
        raise not_found("Coach")
    return member


async def set_blocked_until(uow: UnitOfWork, user_id: uuid.UUID, until: datetime | None) -> None:
    await repository.update_member(uow, user_id, {"blocked_until": until})


async def set_member_active(uow: UnitOfWork, user_id: uuid.UUID, active: bool) -> None:
    await repository.update_member(uow, user_id, {"active": active})


async def member_profile(uow: UnitOfWork, user_id: uuid.UUID, role: str) -> MemberOut | None:
    row = await repository.member_with_user(uow, user_id, role)
    return None if row is None else MemberOut.model_validate(row._mapping)


async def list_member_profiles(
    uow: UnitOfWork,
    *,
    role: str,
    search: str | None,
    cursor: str | None,
    limit: int | None,
    now: datetime | None = None,
) -> Page[MemberOut]:
    size = clamp_limit(limit)
    rows = await repository.list_members(uow, role=role, search=search, limit=size, after=decode_cursor(cursor))
    items = [MemberOut.model_validate(r._mapping) for r in rows[:size]]
    if role == "client" and now is not None:
        summaries = await repository.client_summaries(uow, [i.user_id for i in items], now)
        for item in items:
            if (summary := summaries.get(item.user_id)) is not None:
                item.credits_available = int(summary.credits_available)
                item.next_expiry = summary.next_expiry
                item.last_visit = summary.last_visit
    nxt = encode_cursor(rows[size - 1].created_at, rows[size - 1].id) if len(rows) > size else None
    return Page[MemberOut](items=items, next_cursor=nxt)


def to_out(ctx: StudioContext) -> StudioOut:
    return StudioOut(
        id=ctx.id,
        name=ctx.name,
        slug=ctx.slug,
        timezone=ctx.timezone,
        policies=ctx.policies,
        active=ctx.active,
    )


# ---------------------------------------------------------------- use cases


async def get_studio(db: Database, principal: Principal) -> StudioOut:
    async with db.tenant(principal.studio_id) as uow:
        return to_out(await current(uow))


async def update_studio(db: Database, principal: Principal, patch: StudioPatch) -> StudioOut:
    async with db.tenant(principal.studio_id) as uow:
        before = await current(uow)
        fields: dict[str, Any] = {}
        if patch.name is not None:
            fields["name"] = patch.name
        if patch.timezone is not None:
            if not is_valid_timezone(patch.timezone):
                raise AppError("VALIDATION_ERROR", "Unknown timezone")
            fields["timezone"] = patch.timezone
        if patch.policies is not None:
            merged = before.policies.model_dump() | patch.policies.model_dump(exclude_none=True)
            fields["policies"] = StudioPolicies.model_validate(merged).model_dump()
        if not fields:
            return to_out(before)
        after = _ctx(await repository.update(uow, fields))
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="studio.updated",
            entity="studio",
            entity_id=after.id,
            before={"name": before.name, "timezone": before.timezone, "policies": before.policies.model_dump()},
            after={"name": after.name, "timezone": after.timezone, "policies": after.policies.model_dump()},
        )
        return to_out(after)


async def search_public(db: Database, query: str, limit: int = 5) -> list[PublicStudioOut]:
    async with db.tenant(None) as uow:
        rows = await repository.search_public(uow, query, limit)
    return [PublicStudioOut(name=r.name, slug=r.slug) for r in rows]


async def public_studio(db: Database, slug: str) -> PublicStudioOut:
    async with db.tenant(None) as uow:
        row = await repository.public_by_slug(uow, slug)
    if row is None:
        raise not_found("Studio")
    return PublicStudioOut(name=row.name, slug=row.slug)


async def user_studio_count(uow: UnitOfWork, user_id: uuid.UUID) -> int:
    return await repository.user_studio_count(uow, user_id)
