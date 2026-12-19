from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from app.core.db import UnitOfWork


async def insert(
    uow: UnitOfWork,
    *,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
    template: str,
    subject: str,
    body_text: str,
    body_html: str,
    created_at: datetime,
) -> uuid.UUID | None:
    row = await uow.first(
        "INSERT INTO notifications (studio_id, user_id, event_id, template, subject, body_text, body_html, created_at) "
        "VALUES (:sid, :uid, :eid, :tpl, :subject, :text, :html, :at) "
        "ON CONFLICT (event_id, user_id) DO NOTHING RETURNING id",
        {
            "sid": uow.studio_id,
            "uid": user_id,
            "eid": event_id,
            "tpl": template,
            "subject": subject,
            "text": body_text,
            "html": body_html,
            "at": created_at,
        },
    )
    return None if row is None else row.id


async def mark(uow: UnitOfWork, notification_id: uuid.UUID, status: str, sent_at: datetime | None) -> None:
    await uow.execute(
        "UPDATE notifications SET status = :st, sent_at = :at WHERE id = :id",
        {"st": status, "at": sent_at, "id": notification_id},
    )


async def page_for_user(
    uow: UnitOfWork, user_id: uuid.UUID, *, limit: int, after: tuple[datetime, uuid.UUID] | None
) -> list[Row[Any]]:
    clause = ""
    params: dict[str, Any] = {"uid": user_id, "limit": limit + 1}
    if after is not None:
        clause = "AND (created_at, seq) < (:at, (SELECT n.seq FROM notifications n WHERE n.id = :nid))"
        params.update(at=after[0], nid=after[1])
    return await uow.all(
        "SELECT id, template, subject, body_text, body_html, status, sent_at, read_at, created_at FROM notifications "
        f"WHERE user_id = :uid {clause} ORDER BY created_at DESC, seq DESC LIMIT :limit",
        params,
    )


async def unread_count(uow: UnitOfWork, user_id: uuid.UUID) -> int:
    value = await uow.scalar(
        "SELECT count(*) FROM notifications WHERE user_id = :uid AND read_at IS NULL", {"uid": user_id}
    )
    return int(value)


async def mark_read(uow: UnitOfWork, user_id: uuid.UUID, notification_id: uuid.UUID, at: datetime) -> bool:
    """Only the recipient's own message; the first opening is the one remembered."""
    row = await uow.first(
        "UPDATE notifications SET read_at = coalesce(read_at, :at) WHERE id = :id AND user_id = :uid RETURNING id",
        {"id": notification_id, "uid": user_id, "at": at},
    )
    return row is not None
