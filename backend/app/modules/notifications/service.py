"""Outbox event handler that turns domain events into stored (and optionally sent) emails."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from app.core.clock import Clock
from app.core.db import Database, UnitOfWork
from app.core.errors import not_found
from app.core.outbox import EventHandler, OutboxEvent
from app.core.pagination import Page, clamp_limit, decode_cursor, encode_cursor
from app.core.security import Principal
from app.modules.catalog import service as catalog
from app.modules.identity import service as identity
from app.modules.notifications import repository
from app.modules.notifications.domain import render
from app.modules.notifications.email import EmailSender, StoreOnlySender
from app.modules.notifications.schemas import NotificationOut, UnreadOut
from app.modules.studios import service as studios


def make_handler(sender: EmailSender, clock: Clock) -> EventHandler:
    async def handle(uow: UnitOfWork, event: OutboxEvent) -> None:
        payload: dict[str, Any] = dict(event.payload)
        recipient = payload.get("client_id")
        if recipient is None:
            return
        user = await identity.get_user(uow, uuid.UUID(str(recipient)))
        if user is None:
            return
        ctx = await studios.current(uow)
        if "session_id" in payload:
            session = await catalog.get_session_out(uow, uuid.UUID(str(payload["session_id"])))
            payload.setdefault("class_name", session.class_name)
            payload.setdefault("starts_at", session.starts_at)
            if event.type == "booking.confirmed":
                # The deadline to cancel without losing the credit, said in the email (audit I9).
                payload.setdefault(
                    "late_cancel_from", session.starts_at - timedelta(hours=ctx.policies.cancel_cutoff_hours)
                )
        email = render(event.type, payload, name=user.full_name, studio=ctx.name, timezone=ctx.timezone)
        if email is None:
            return
        notification_id = await repository.insert(
            uow,
            user_id=user.id,
            event_id=event.id,
            template=email.template,
            subject=email.subject,
            body_text=email.body_text,
            body_html=email.body_html,
            created_at=clock.now(),
        )
        if notification_id is None:
            return  # already delivered by an earlier attempt
        await sender.send(user.email, email)
        if not isinstance(sender, StoreOnlySender):
            await repository.mark(uow, notification_id, "sent", clock.now())

    return handle


async def my_inbox(
    db: Database, principal: Principal, *, cursor: str | None, limit: int | None
) -> Page[NotificationOut]:
    size = clamp_limit(limit)
    async with db.tenant(principal.studio_id) as uow:
        rows = await repository.page_for_user(uow, principal.user_id, limit=size, after=decode_cursor(cursor))
    items = [NotificationOut.model_validate(r._mapping) for r in rows[:size]]
    nxt = encode_cursor(rows[size - 1].created_at, rows[size - 1].id) if len(rows) > size else None
    return Page[NotificationOut](items=items, next_cursor=nxt)


async def unread_count(db: Database, principal: Principal) -> UnreadOut:
    async with db.tenant(principal.studio_id) as uow:
        return UnreadOut(unread=await repository.unread_count(uow, principal.user_id))


async def mark_read(db: Database, principal: Principal, notification_id: uuid.UUID, *, clock: Clock) -> None:
    async with db.tenant(principal.studio_id) as uow:
        if not await repository.mark_read(uow, principal.user_id, notification_id, clock.now()):
            raise not_found("Notification")
