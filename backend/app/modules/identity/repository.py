from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from app.core.db import UnitOfWork

_USER_COLS = "id, email, password_hash, full_name, phone, must_change_password, created_at"


async def get_user_by_email(uow: UnitOfWork, email: str) -> Row[Any] | None:
    return await uow.first(f"SELECT {_USER_COLS} FROM users WHERE email = :email", {"email": email})


async def get_user(uow: UnitOfWork, user_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(f"SELECT {_USER_COLS} FROM users WHERE id = :id", {"id": user_id})


async def get_users(uow: UnitOfWork, ids: list[uuid.UUID]) -> list[Row[Any]]:
    if not ids:
        return []
    return await uow.all(f"SELECT {_USER_COLS} FROM users WHERE id = ANY(:ids)", {"ids": ids})


async def insert_user(
    uow: UnitOfWork,
    *,
    email: str,
    password_hash: str,
    full_name: str,
    phone: str | None,
    must_change_password: bool,
) -> Row[Any]:
    return await uow.one(
        "INSERT INTO users (email, password_hash, full_name, phone, must_change_password) "
        f"VALUES (:email, :ph, :name, :phone, :mcp) RETURNING {_USER_COLS}",
        {"email": email, "ph": password_hash, "name": full_name, "phone": phone, "mcp": must_change_password},
    )


async def update_user(uow: UnitOfWork, user_id: uuid.UUID, fields: dict[str, Any]) -> Row[Any] | None:
    sets = ", ".join(f"{k} = :{k}" for k in fields)
    return await uow.first(
        f"UPDATE users SET {sets} WHERE id = :uid RETURNING {_USER_COLS}", {**fields, "uid": user_id}
    )


async def insert_refresh_token(
    uow: UnitOfWork,
    *,
    user_id: uuid.UUID,
    token_hash: str,
    family_id: uuid.UUID,
    expires_at: datetime,
) -> uuid.UUID:
    row = await uow.one(
        "INSERT INTO refresh_tokens (studio_id, user_id, token_hash, family_id, expires_at) "
        "VALUES (:sid, :uid, :hash, :fam, :exp) RETURNING id",
        {"sid": uow.studio_id, "uid": user_id, "hash": token_hash, "fam": family_id, "exp": expires_at},
    )
    token_id: uuid.UUID = row.id
    return token_id


async def find_refresh_token_tenant(uow: UnitOfWork, token_hash: str) -> Row[Any] | None:
    return await uow.first("SELECT id, studio_id FROM app_find_refresh_token(:hash)", {"hash": token_hash})


async def lock_refresh_token(uow: UnitOfWork, token_id: uuid.UUID) -> Row[Any] | None:
    return await uow.first(
        "SELECT id, user_id, family_id, expires_at, revoked_at, replaced_by "
        "FROM refresh_tokens WHERE id = :id FOR UPDATE",
        {"id": token_id},
    )


async def revoke_token(uow: UnitOfWork, token_id: uuid.UUID, now: datetime, replaced_by: uuid.UUID | None) -> None:
    await uow.execute(
        "UPDATE refresh_tokens SET revoked_at = :now, replaced_by = :rep WHERE id = :id",
        {"now": now, "rep": replaced_by, "id": token_id},
    )


async def revoke_family(uow: UnitOfWork, family_id: uuid.UUID, now: datetime) -> None:
    await uow.execute(
        "UPDATE refresh_tokens SET revoked_at = :now WHERE family_id = :fam AND revoked_at IS NULL",
        {"now": now, "fam": family_id},
    )


async def revoke_user_tokens(uow: UnitOfWork, user_id: uuid.UUID, now: datetime) -> None:
    await uow.execute(
        "UPDATE refresh_tokens SET revoked_at = :now WHERE user_id = :uid AND revoked_at IS NULL",
        {"now": now, "uid": user_id},
    )
