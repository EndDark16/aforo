from __future__ import annotations

from datetime import timedelta

import httpx

from app.core.db import Database
from tests import helpers
from tests.conftest import T0


async def test_health_and_ready(client: httpx.AsyncClient) -> None:
    assert (await client.get("/health")).json() == {"status": "ok", "commit": "dev"}
    ready = await client.get("/ready")
    assert ready.status_code == 200
    assert ready.headers["x-request-id"]


async def test_book_happy_path(client: httpx.AsyncClient, db: Database) -> None:
    studio = await helpers.ready_studio(client)
    buyer = await helpers.register_client(client, studio)
    await helpers.sell(client, studio, buyer)
    sid = await helpers.session(db, studio, T0 + timedelta(days=1))
    response = await helpers.book(client, buyer, sid)
    assert response.status_code == 201, response.text
    assert response.json()["credits_available"] == 7
    assert await helpers.ledger_balanced(db, studio.id)
