"""Unread inbox messages (audit I10)."""

from __future__ import annotations

import uuid

import httpx

from app.core.db import Database
from tests import helpers


async def _inbox(client: httpx.AsyncClient, actor: helpers.Actor) -> list[dict[str, object]]:
    items: list[dict[str, object]] = (await client.get("/v1/notifications/me", headers=actor.headers)).json()["items"]
    return items


async def test_messages_start_unread_and_are_read_once_opened(client: httpx.AsyncClient, db: Database) -> None:
    studio = await helpers.ready_studio(client)
    member = await helpers.register_client(client, studio)
    other = await helpers.register_client(client, studio)
    async with db.tenant(studio.id) as uow:
        for subject in ("Uno", "Dos"):
            await uow.execute(
                "INSERT INTO notifications (studio_id, user_id, template, subject, body_text, body_html) "
                "VALUES (:sid, :uid, 'purchase.created', :s, 'x', 'x')",
                {"sid": studio.id, "uid": member.user_id, "s": subject},
            )
    unread = (await client.get("/v1/notifications/me/unread", headers=member.headers)).json()
    assert unread == {"unread": 2}
    first = (await _inbox(client, member))[0]
    assert first["read_at"] is None

    # Someone else cannot mark it; the owner of the message can, and twice changes nothing.
    url = f"/v1/notifications/{first['id']}/read"
    assert (await client.post(url, headers=other.headers)).status_code == 404
    assert (await client.post(url, headers=member.headers)).status_code == 204
    read_at = (await _inbox(client, member))[0]["read_at"]
    assert read_at is not None
    assert (await client.post(url, headers=member.headers)).status_code == 204
    assert (await _inbox(client, member))[0]["read_at"] == read_at
    unread = (await client.get("/v1/notifications/me/unread", headers=member.headers)).json()
    assert unread == {"unread": 1}
    missing = await client.post(f"/v1/notifications/{uuid.uuid4()}/read", headers=member.headers)
    assert missing.status_code == 404
