from __future__ import annotations

import uuid
from datetime import datetime

from app.core.db import UnitOfWork


async def purge_demo_studio(uow: UnitOfWork) -> int:
    """Calls the SECURITY DEFINER purge, which only ever touches the ``pulso-demo`` tenant."""
    value = await uow.scalar("SELECT app_purge_demo_studio()")
    return int(value)


async def mark_members_demo(uow: UnitOfWork) -> None:
    await uow.execute("UPDATE studio_members SET is_demo = true")


async def settle_pending_outbox(uow: UnitOfWork, at: datetime) -> int:
    """Historical seed events are marked processed so the demo inbox only shows fresh mail."""
    rows = await uow.all(
        "UPDATE outbox_events SET processed_at = :at WHERE processed_at IS NULL RETURNING id", {"at": at}
    )
    return len(rows)


async def demo_user_id(uow: UnitOfWork, email: str) -> uuid.UUID | None:
    row = await uow.first(
        "SELECT u.id FROM users u JOIN studio_members m ON m.user_id = u.id WHERE u.email = :email AND m.is_demo",
        {"email": email},
    )
    return None if row is None else row.id
