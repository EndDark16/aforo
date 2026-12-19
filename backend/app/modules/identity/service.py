"""Identity use cases: registration, login, refresh rotation, passwords and coaches."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.exc import IntegrityError

from app.core.clock import Clock
from app.core.db import Database, UnitOfWork, constraint_name
from app.core.errors import AppError, not_found
from app.core.pagination import Page
from app.core.rate_limit import LoginLockout
from app.core.security import (
    ACCESS_TOKEN_TTL,
    REFRESH_TOKEN_TTL,
    Principal,
    Role,
    create_access_token,
    generate_temporary_password,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.modules.audit import service as audit
from app.modules.credits import service as credits
from app.modules.identity import repository
from app.modules.identity.domain import (
    RefreshOutcome,
    normalize_email,
    refresh_outcome,
    validate_password,
)
from app.modules.identity.schemas import (
    AuthSessionOut,
    ChangePasswordIn,
    ClientCreatedOut,
    ClientCreateIn,
    CoachCreatedOut,
    CoachCreateIn,
    CoachPatch,
    LoginIn,
    MeOut,
    PasswordResetOut,
    RegisterClientIn,
    RegisterStudioIn,
    StudioBrief,
    UserOut,
)
from app.modules.studios import service as studios
from app.modules.studios.domain import is_valid_slug
from app.modules.studios.schemas import MemberOut


@dataclass(frozen=True, slots=True)
class IssuedSession:
    body: AuthSessionOut
    refresh_token: str


@dataclass(frozen=True, slots=True)
class UserRecord:
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None


def _user_out(row: Any) -> UserOut:
    return UserOut(id=row.id, email=row.email, full_name=row.full_name, phone=row.phone)


async def _issue(
    uow: UnitOfWork,
    *,
    user: UserOut,
    studio: StudioBrief,
    role: Role,
    must_change_password: bool,
    secret: str,
    now: datetime,
    family_id: uuid.UUID | None = None,
) -> tuple[IssuedSession, uuid.UUID]:
    principal = Principal(user_id=user.id, studio_id=studio.id, role=role, must_change_password=must_change_password)
    raw = new_refresh_token()
    token_id = await repository.insert_refresh_token(
        uow,
        user_id=user.id,
        token_hash=hash_token(raw),
        family_id=family_id or uuid.uuid4(),
        expires_at=now + REFRESH_TOKEN_TTL,
    )
    body = AuthSessionOut(
        access_token=create_access_token(principal, secret, now),
        expires_in=int(ACCESS_TOKEN_TTL.total_seconds()),
        role=role,
        must_change_password=must_change_password,
        user=user,
        studio=studio,
    )
    return IssuedSession(body=body, refresh_token=raw), token_id


def _as_role(value: str) -> Role:
    if value == "owner":
        return "owner"
    if value == "coach":
        return "coach"
    return "client"


# ---------------------------------------------------------------- in-transaction helpers


async def get_user(uow: UnitOfWork, user_id: uuid.UUID) -> UserRecord | None:
    row = await repository.get_user(uow, user_id)
    if row is None:
        return None
    return UserRecord(id=row.id, email=row.email, full_name=row.full_name, phone=row.phone)


async def get_users(uow: UnitOfWork, ids: list[uuid.UUID]) -> dict[uuid.UUID, UserRecord]:
    rows = await repository.get_users(uow, ids)
    return {r.id: UserRecord(id=r.id, email=r.email, full_name=r.full_name, phone=r.phone) for r in rows}


async def create_user(
    uow: UnitOfWork,
    *,
    email: str,
    password: str,
    full_name: str,
    phone: str | None,
    must_change_password: bool = False,
) -> UserOut:
    validate_password(password)
    try:
        async with uow.conn.begin_nested():
            row = await repository.insert_user(
                uow,
                email=normalize_email(email),
                password_hash=hash_password(password),
                full_name=full_name.strip(),
                phone=phone,
                must_change_password=must_change_password,
            )
    except IntegrityError as exc:
        if constraint_name(exc) == "users_email_key":
            raise AppError("EMAIL_TAKEN", "This email is already registered") from exc
        raise
    return _user_out(row)


# ---------------------------------------------------------------- use cases


async def register_studio(db: Database, data: RegisterStudioIn, *, secret: str, clock: Clock) -> IssuedSession:
    if not is_valid_slug(data.studio_slug):
        raise AppError("VALIDATION_ERROR", "Invalid studio slug")
    now = clock.now()
    studio_id = uuid.uuid4()
    async with db.tenant(None) as uow:
        if await studios.find_by_slug(uow, data.studio_slug) is not None:
            raise AppError("CONFLICT", "This studio address is already taken", extra={"field": "studio_slug"})
        user = await create_user(
            uow,
            email=data.owner.email,
            password=data.owner.password,
            full_name=data.owner.full_name,
            phone=data.owner.phone,
        )
        try:
            async with uow.conn.begin_nested():
                ctx = await studios.create(
                    uow,
                    studio_id=studio_id,
                    name=data.studio_name.strip(),
                    slug=data.studio_slug,
                    timezone=data.timezone,
                )
        except IntegrityError as exc:
            if constraint_name(exc) == "studios_slug_key":
                raise AppError(
                    "CONFLICT", "This studio address is already taken", extra={"field": "studio_slug"}
                ) from exc
            raise
        await studios.add_member(uow, user_id=user.id, role="owner")
        await audit.record(
            uow,
            actor_id=user.id,
            action="studio.created",
            entity="studio",
            entity_id=studio_id,
            after={"name": ctx.name, "slug": ctx.slug},
        )
        issued, _ = await _issue(
            uow,
            user=user,
            studio=StudioBrief(id=ctx.id, name=ctx.name, slug=ctx.slug, timezone=ctx.timezone),
            role="owner",
            must_change_password=False,
            secret=secret,
            now=now,
        )
        return issued


async def register_client(
    db: Database, data: RegisterClientIn, *, secret: str, clock: Clock, is_demo: bool = False
) -> IssuedSession:
    now = clock.now()
    async with db.tenant(None) as uow:
        ref = await studios.find_by_slug(uow, data.studio_slug)
        if ref is None or not ref.active:
            raise not_found("Studio")
        await uow.set_studio(ref.id)
        ctx = await studios.current(uow)
        existing = await repository.get_user_by_email(uow, normalize_email(data.email))
        if existing is None:
            user = await create_user(
                uow, email=data.email, password=data.password, full_name=data.full_name, phone=data.phone
            )
            must_change = False
        else:
            if not verify_password(data.password, existing.password_hash):
                raise AppError(
                    "EMAIL_TAKEN",
                    "This email already has an account. Use its password to join this studio.",
                )
            if await studios.get_membership(uow, existing.id) is not None:
                raise AppError("EMAIL_TAKEN", "You are already registered in this studio")
            user = _user_out(existing)
            must_change = bool(existing.must_change_password)
        await studios.add_member(uow, user_id=user.id, role="client", is_demo=is_demo)
        await audit.record(
            uow,
            actor_id=user.id,
            action="client.registered",
            entity="member",
            entity_id=user.id,
            after={"full_name": user.full_name, "email": user.email, "privacy_accepted_at": now.isoformat()},
        )
        issued, _ = await _issue(
            uow,
            user=user,
            studio=StudioBrief(id=ctx.id, name=ctx.name, slug=ctx.slug, timezone=ctx.timezone),
            role="client",
            must_change_password=must_change,
            secret=secret,
            now=now,
        )
        return issued


async def login(db: Database, data: LoginIn, *, secret: str, clock: Clock, lockout: LoginLockout) -> IssuedSession:
    now = clock.now()
    key = LoginLockout.key(data.studio_slug, data.email)
    lockout.check(key, now)
    async with db.tenant(None) as uow:
        ref = await studios.find_by_slug(uow, data.studio_slug)
        row = None
        member = None
        if ref is not None and ref.active:
            await uow.set_studio(ref.id)
            row = await repository.get_user_by_email(uow, normalize_email(data.email))
            if row is not None:
                member = await studios.get_membership(uow, row.id)
        password_ok = verify_password(data.password, row.password_hash if row is not None else None)
        if ref is None or row is None or member is None or not member.active or not password_ok:
            failed = True
        else:
            failed = False
            ctx = await studios.current(uow)
            issued, _ = await _issue(
                uow,
                user=_user_out(row),
                studio=StudioBrief(id=ctx.id, name=ctx.name, slug=ctx.slug, timezone=ctx.timezone),
                role=_as_role(member.role),
                must_change_password=bool(row.must_change_password),
                secret=secret,
                now=now,
            )
    if failed:
        lockout.failure(key, now)
        raise AppError("INVALID_CREDENTIALS", "Studio, email or password is incorrect")
    lockout.success(key)
    return issued


async def login_as(
    db: Database, *, studio_id: uuid.UUID, user_id: uuid.UUID, secret: str, clock: Clock
) -> IssuedSession:
    """Issue a session for a known member (demo one-click login)."""
    now = clock.now()
    async with db.tenant(studio_id) as uow:
        row = await repository.get_user(uow, user_id)
        member = await studios.get_membership(uow, user_id)
        if row is None or member is None or not member.active:
            raise not_found("User")
        ctx = await studios.current(uow)
        issued, _ = await _issue(
            uow,
            user=_user_out(row),
            studio=StudioBrief(id=ctx.id, name=ctx.name, slug=ctx.slug, timezone=ctx.timezone),
            role=_as_role(member.role),
            must_change_password=bool(row.must_change_password),
            secret=secret,
            now=now,
        )
        return issued


async def refresh(db: Database, raw_token: str | None, *, secret: str, clock: Clock) -> IssuedSession:
    if not raw_token:
        raise AppError("UNAUTHENTICATED", "Missing refresh token")
    now = clock.now()
    token_hash = hash_token(raw_token)
    reuse = False
    issued: IssuedSession | None = None
    async with db.tenant(None) as uow:
        found = await repository.find_refresh_token_tenant(uow, token_hash)
        if found is None:
            raise AppError("UNAUTHENTICATED", "Invalid refresh token")
        await uow.set_studio(found.studio_id)
        token = await repository.lock_refresh_token(uow, found.id)
        if token is None:  # pragma: no cover - the row was just found under the same tenant
            raise AppError("UNAUTHENTICATED", "Invalid refresh token")
        outcome = refresh_outcome(revoked_at=token.revoked_at, expires_at=token.expires_at, now=now)
        if outcome is RefreshOutcome.REUSE_DETECTED:
            await repository.revoke_family(uow, token.family_id, now)
            await audit.record(
                uow,
                actor_id=token.user_id,
                action="auth.refresh_reuse_detected",
                entity="refresh_token_family",
                entity_id=token.family_id,
            )
            reuse = True
        elif outcome is RefreshOutcome.ROTATE:
            row = await repository.get_user(uow, token.user_id)
            member = await studios.get_membership(uow, token.user_id)
            if row is None or member is None or not member.active:
                await repository.revoke_family(uow, token.family_id, now)
            else:
                ctx = await studios.current(uow)
                issued, new_id = await _issue(
                    uow,
                    user=_user_out(row),
                    studio=StudioBrief(id=ctx.id, name=ctx.name, slug=ctx.slug, timezone=ctx.timezone),
                    role=_as_role(member.role),
                    must_change_password=bool(row.must_change_password),
                    secret=secret,
                    now=now,
                    family_id=token.family_id,
                )
                await repository.revoke_token(uow, token.id, now, new_id)
    if reuse:
        raise AppError("UNAUTHENTICATED", "Refresh token reuse detected; please sign in again")
    if issued is None:
        raise AppError("UNAUTHENTICATED", "Session expired; please sign in again")
    return issued


async def logout(db: Database, raw_token: str | None, *, clock: Clock) -> None:
    if not raw_token:
        return
    now = clock.now()
    async with db.tenant(None) as uow:
        found = await repository.find_refresh_token_tenant(uow, hash_token(raw_token))
        if found is None:
            return
        await uow.set_studio(found.studio_id)
        token = await repository.lock_refresh_token(uow, found.id)
        if token is not None:
            await repository.revoke_family(uow, token.family_id, now)


async def change_password(
    db: Database, principal: Principal, data: ChangePasswordIn, *, secret: str, clock: Clock
) -> IssuedSession:
    validate_password(data.new_password)
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        row = await repository.get_user(uow, principal.user_id)
        if row is None:
            raise not_found("User")
        if not verify_password(data.current_password, row.password_hash):
            raise AppError("INVALID_CREDENTIALS", "Current password is incorrect")
        if data.current_password == data.new_password:
            raise AppError("VALIDATION_ERROR", "The new password must be different")
        updated = await repository.update_user(
            uow,
            principal.user_id,
            {"password_hash": hash_password(data.new_password), "must_change_password": False},
        )
        # Every other session of this user (in any studio of this tenant) is revoked.
        await repository.revoke_user_tokens(uow, principal.user_id, now)
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="auth.password_changed",
            entity="user",
            entity_id=principal.user_id,
        )
        ctx = await studios.current(uow)
        issued, _ = await _issue(
            uow,
            user=_user_out(updated),
            studio=StudioBrief(id=ctx.id, name=ctx.name, slug=ctx.slug, timezone=ctx.timezone),
            role=principal.role,
            must_change_password=False,
            secret=secret,
            now=now,
        )
        return issued


async def me(db: Database, principal: Principal, *, clock: Clock) -> MeOut:
    now = clock.now()
    async with db.tenant(principal.studio_id) as uow:
        row = await repository.get_user(uow, principal.user_id)
        member = await studios.get_membership(uow, principal.user_id)
        if row is None or member is None:
            raise not_found("User")
        ctx = await studios.current(uow)
        balance = await credits.live_balance(uow, principal.user_id, now) if member.role == "client" else 0
        return MeOut(
            user=_user_out(row),
            studio=StudioBrief(id=ctx.id, name=ctx.name, slug=ctx.slug, timezone=ctx.timezone),
            role=member.role,
            must_change_password=bool(row.must_change_password),
            blocked_until=member.blocked_until if member.blocked_until and member.blocked_until > now else None,
            credits_available=balance,
            is_demo=member.is_demo,
            cancel_cutoff_hours=ctx.policies.cancel_cutoff_hours,
            offer_ttl_minutes=ctx.policies.offer_ttl_minutes,
        )


async def create_coach(db: Database, principal: Principal, data: CoachCreateIn) -> CoachCreatedOut:
    temporary = generate_temporary_password()
    async with db.tenant(principal.studio_id) as uow:
        existing = await repository.get_user_by_email(uow, normalize_email(data.email))
        if existing is not None:
            if await studios.get_membership(uow, existing.id) is not None:
                raise AppError("EMAIL_TAKEN", "This person is already a member of the studio")
            # Existing account from another studio: link it without touching its password.
            user_id = existing.id
            temp_out = ""
        else:
            user = await create_user(
                uow,
                email=data.email,
                password=temporary,
                full_name=data.full_name,
                phone=data.phone,
                must_change_password=True,
            )
            user_id = user.id
            temp_out = temporary
        await studios.add_member(uow, user_id=user_id, role="coach")
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="coach.created",
            entity="member",
            entity_id=user_id,
            after={"full_name": data.full_name, "email": data.email},
        )
        profile = await studios.member_profile(uow, user_id, "coach")
        if profile is None:  # pragma: no cover - inserted just above
            raise not_found("Coach")
        return CoachCreatedOut(coach=profile, temporary_password=temp_out)


async def list_coaches(db: Database, principal: Principal, *, cursor: str | None, limit: int | None) -> Page[MemberOut]:
    async with db.tenant(principal.studio_id) as uow:
        return await studios.list_member_profiles(uow, role="coach", search=None, cursor=cursor, limit=limit)


async def update_coach(db: Database, principal: Principal, coach_id: uuid.UUID, data: CoachPatch) -> MemberOut:
    async with db.tenant(principal.studio_id) as uow:
        before = await studios.member_profile(uow, coach_id, "coach")
        if before is None:
            raise not_found("Coach")
        user_fields = {k: v for k, v in data.model_dump(exclude_unset=True).items() if k in ("full_name", "phone")}
        if user_fields:
            await repository.update_user(uow, coach_id, user_fields)
        if data.active is not None:
            await studios.set_member_active(uow, coach_id, data.active)
        after = await studios.member_profile(uow, coach_id, "coach")
        if after is None:  # pragma: no cover
            raise not_found("Coach")
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="coach.updated",
            entity="member",
            entity_id=coach_id,
            before=before.model_dump(),
            after=after.model_dump(),
        )
        return after


async def set_password(uow: UnitOfWork, user_id: uuid.UUID, password: str) -> None:
    """Set a known password without forcing a change (used by the demo seed and admin CLI)."""
    validate_password(password)
    await repository.update_user(
        uow, user_id, {"password_hash": hash_password(password), "must_change_password": False}
    )


async def reset_password(db: Database, principal: Principal, user_id: uuid.UUID, *, clock: Clock) -> PasswordResetOut:
    """The owner gives a client or coach a temporary password (they forgot theirs)."""
    temporary = generate_temporary_password()
    async with db.tenant(principal.studio_id) as uow:
        member = await studios.get_membership(uow, user_id)
        if member is None or member.role not in ("client", "coach"):
            raise not_found("Member")
        if member.is_demo:
            raise AppError("CONFLICT", "Demo passwords cannot be reset")
        if await studios.user_studio_count(uow, user_id) > 1:
            # The same account signs in to another studio: resetting it here would lock them out there.
            raise AppError("CONFLICT", "This person also uses this account in another studio")
        await repository.update_user(
            uow, user_id, {"password_hash": hash_password(temporary), "must_change_password": True}
        )
        await repository.revoke_user_tokens(uow, user_id, clock.now())
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="member.password_reset",
            entity="member",
            entity_id=user_id,
        )
    return PasswordResetOut(temporary_password=temporary)


async def create_client(db: Database, principal: Principal, data: ClientCreateIn, *, clock: Clock) -> ClientCreatedOut:
    """Staff sign up a client at the front desk, to sell them a package right away (audit I7)."""
    temporary = generate_temporary_password()
    async with db.tenant(principal.studio_id) as uow:
        existing = await repository.get_user_by_email(uow, normalize_email(data.email))
        if existing is not None:
            if await studios.get_membership(uow, existing.id) is not None:
                raise AppError("EMAIL_TAKEN", "This person is already a member of the studio")
            # An account from another studio joins with the password it already has.
            user_id = existing.id
            temp_out = ""
        else:
            user = await create_user(
                uow,
                email=data.email,
                password=temporary,
                full_name=data.full_name,
                phone=data.phone,
                must_change_password=True,
            )
            user_id = user.id
            temp_out = temporary
        await studios.add_member(uow, user_id=user_id, role="client")
        await audit.record(
            uow,
            actor_id=principal.user_id,
            action="client.created",
            entity="member",
            entity_id=user_id,
            after={
                "full_name": data.full_name,
                "email": data.email,
                "privacy_accepted_at": clock.now().isoformat(),
                "privacy_confirmed_by": str(principal.user_id),
            },
        )
        profile = await studios.member_profile(uow, user_id, "client")
        if profile is None:  # pragma: no cover - inserted just above
            raise not_found("Client")
        return ClientCreatedOut(client=profile, temporary_password=temp_out)
