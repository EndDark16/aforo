"""The audit log in sentences, with filters by kind of action and by person (audit I15)."""

from __future__ import annotations

from datetime import timedelta

import httpx

from app.core.db import Database
from tests import helpers
from tests.conftest import T0


async def test_entries_read_as_sentences_and_filter_by_kind_and_person(client: httpx.AsyncClient, db: Database) -> None:
    studio = await helpers.ready_studio(client, capacity=1)
    valentina = await helpers.register_client(client, studio, "Valentina Ríos")
    other = await helpers.register_client(client, studio, "Otro Cliente")
    for person in (valentina, other):
        await helpers.sell(client, studio, person)
    sid = await helpers.session(db, studio, T0 + timedelta(days=1), capacity=1)
    assert (await helpers.book(client, other, sid)).status_code == 201
    joined = await client.post(f"/v1/sessions/{sid}/waitlist", headers=valentina.headers)
    assert joined.status_code == 201, joined.text
    owner = studio.owner.headers

    page = (await client.get("/v1/audit", headers=owner, params={"kind": "waitlist"})).json()["items"]
    assert len(page) == 1
    # T0 + 1 day is Tuesday 3 March, 7:00 in Bogotá.
    types = (await client.get("/v1/class-types", headers=owner)).json()
    class_name = types[0]["name"]
    assert page[0]["summary"] == (
        f"Valentina Ríos se unió a la lista de espera de {class_name} · mar 3 mar 7:00 a. m. (puesto 1)"
    )
    assert page[0]["subject_name"] == "Valentina Ríos"

    sales = (await client.get("/v1/audit", headers=owner, params={"kind": "sales"})).json()["items"]
    assert {e["summary"].split(" a ")[1].split(" por ")[0] for e in sales} == {"Valentina Ríos", "Otro Cliente"}
    assert all(e["summary"].endswith("(efectivo)") for e in sales)

    mine = (await client.get("/v1/audit", headers=owner, params={"person_id": str(valentina.user_id)})).json()["items"]
    assert {e["action"] for e in mine} == {"client.registered", "purchase.created", "waitlist.joined"}

    people = (await client.get("/v1/audit/people", headers=owner)).json()
    names = [p["full_name"] for p in people]
    assert "Valentina Ríos" in names and "Otro Cliente" in names
    assert names == sorted(names)

    assert (await client.get("/v1/audit", headers=owner, params={"kind": "nope"})).status_code == 422
    assert (await client.get("/v1/audit/people", headers=valentina.headers)).status_code == 403
