"""Clients signed up at the front desk (audit I7)."""

from __future__ import annotations

import httpx

from tests import helpers


def _new(email: str, **extra: object) -> dict[str, object]:
    return {"full_name": "Rosa Recepción", "email": email, "phone": "3100000099", **extra}


async def test_staff_sign_up_a_client_who_then_changes_the_password(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    coach = studio.owner
    email = f"rosa-{studio.slug}@example.com"
    created = await client.post("/v1/clients", headers=coach.headers, json=_new(email, privacy_confirmed_by_staff=True))
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["client"]["full_name"] == "Rosa Recepción"
    assert body["client"]["role"] == "client"
    login = await client.post(
        "/v1/auth/login",
        json={"studio_slug": studio.slug, "email": email, "password": body["temporary_password"]},
    )
    assert login.status_code == 200
    assert login.json()["must_change_password"] is True
    # Found by phone in the sale dialog's search.
    found = await client.get("/v1/clients", headers=coach.headers, params={"q": "3100000099"})
    assert [c["email"] for c in found.json()["items"]] == [email]
    audit = await client.get("/v1/audit", headers=studio.owner.headers)
    entry = next(e for e in audit.json()["items"] if e["action"] == "client.created")
    assert entry["after"]["privacy_confirmed_by"] == str(coach.user_id)


async def test_staff_must_confirm_the_data_authorisation(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    email = f"sin-{studio.slug}@example.com"
    for extra in ({}, {"privacy_confirmed_by_staff": False}):
        response = await client.post("/v1/clients", headers=studio.owner.headers, json=_new(email, **extra))
        assert response.status_code == 422


async def test_an_existing_account_joins_without_a_new_password(client: httpx.AsyncClient) -> None:
    first = await helpers.register_studio(client)
    second = await helpers.register_studio(client)
    member = await helpers.register_client(client, first)
    joined = await client.post(
        "/v1/clients", headers=second.owner.headers, json=_new(member.email, privacy_confirmed_by_staff=True)
    )
    assert joined.status_code == 201
    assert joined.json()["temporary_password"] == ""
    again = await client.post(
        "/v1/clients", headers=second.owner.headers, json=_new(member.email, privacy_confirmed_by_staff=True)
    )
    assert again.status_code == 409


async def test_clients_cannot_sign_up_other_clients(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    member = await helpers.register_client(client, studio)
    response = await client.post(
        "/v1/clients",
        headers=member.headers,
        json=_new(f"x-{studio.slug}@example.com", privacy_confirmed_by_staff=True),
    )
    assert response.status_code == 403
