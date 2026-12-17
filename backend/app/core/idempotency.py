"""Idempotent execution of POST use cases (table + ``INSERT ... ON CONFLICT DO NOTHING``).

The key row is inserted in the same transaction as the use case. A concurrent request with
the same key blocks on the unique index until the first transaction finishes, then sees the
stored response. Business errors (4xx) are stored too, so retries get the same answer.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from app.core.db import Database, UnitOfWork
from app.core.errors import AppError

Handler = Callable[[UnitOfWork], Awaitable[tuple[int, dict[str, Any]]]]


def canonical_json(body: Any) -> str:
    return json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)


def request_hash(method: str, path: str, body: Any) -> str:
    raw = f"{method.upper()}\n{path}\n{canonical_json(body)}"
    return hashlib.sha256(raw.encode()).hexdigest()


def parse_key(raw: str | None) -> uuid.UUID:
    if not raw:
        raise AppError("IDEMPOTENCY_KEY_REQUIRED", "Send an Idempotency-Key header (UUID)")
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise AppError("IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key must be a UUID") from exc


async def run_idempotent(
    db: Database,
    *,
    studio_id: uuid.UUID,
    user_id: uuid.UUID,
    key: uuid.UUID,
    method: str,
    path: str,
    body: Any,
    handler: Handler,
) -> tuple[int, dict[str, Any]]:
    digest = request_hash(method, path, body)
    result: tuple[int, dict[str, Any]] | None = None
    async with db.tenant(studio_id) as uow:
        inserted = await uow.first(
            "INSERT INTO idempotency_keys (studio_id, user_id, key, request_hash) "
            "VALUES (:sid, :uid, :key, :hash) ON CONFLICT (studio_id, user_id, key) DO NOTHING RETURNING id",
            {"sid": studio_id, "uid": user_id, "key": key, "hash": digest},
        )
        if inserted is not None:
            try:
                async with uow.conn.begin_nested():
                    result = await handler(uow)
            except AppError as exc:
                if exc.status >= 500:
                    raise
                result = (exc.status, exc.to_problem())
            await uow.execute(
                "UPDATE idempotency_keys SET status_code = :status, "
                "response_body = CAST(:body AS jsonb) WHERE id = :id",
                {"status": result[0], "body": canonical_json(result[1]), "id": inserted.id},
            )
    if result is not None:
        return result

    async with db.tenant(studio_id) as uow:
        stored = await uow.one(
            "SELECT request_hash, status_code, response_body FROM idempotency_keys WHERE user_id = :uid AND key = :key",
            {"uid": user_id, "key": key},
        )
    if stored.request_hash != digest:
        raise AppError("IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was already used for another request")
    body_out: dict[str, Any] = stored.response_body
    return int(stored.status_code), body_out
