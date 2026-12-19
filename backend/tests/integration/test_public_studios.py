"""Public studio lookups (sign-in and studio pages) and owner password resets."""

from __future__ import annotations

import httpx

from tests import helpers
from tests.helpers import PASSWORD


async def test_studios_are_found_by_name_or_slug_start(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    name = (await client.get(f"/v1/public/studios/{studio.slug}")).json()["name"]
    by_name = await client.get("/v1/public/studios", params={"q": name.lower()})
    assert by_name.status_code == 200
    assert {"name": name, "slug": studio.slug} in by_name.json()
    by_slug = await client.get("/v1/public/studios", params={"q": studio.slug[:8].upper()})
    assert any(s["slug"] == studio.slug for s in by_slug.json())
    # Only the public name and slug come out, never ids or policies.
    assert set(by_name.json()[0]) == {"name", "slug"}


async def test_search_treats_wildcards_as_text_and_needs_two_letters(client: httpx.AsyncClient) -> None:
    await helpers.register_studio(client)
    assert (await client.get("/v1/public/studios", params={"q": "%%"})).json() == []
    assert (await client.get("/v1/public/studios", params={"q": "__"})).json() == []
    assert (await client.get("/v1/public/studios", params={"q": "a"})).status_code == 422


async def test_public_studio_page_names_the_studio_or_404s(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    found = await client.get(f"/v1/public/studios/{studio.slug.upper()}")
    assert found.status_code == 200
    assert found.json()["slug"] == studio.slug
    missing = await client.get("/v1/public/studios/no-existe")
    assert missing.status_code == 404


async def test_owner_resets_a_client_password(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    member = await helpers.register_client(client, studio)
    response = await client.post(f"/v1/members/{member.user_id}/reset-password", headers=studio.owner.headers)
    assert response.status_code == 200, response.text
    temporary = response.json()["temporary_password"]
    old = await client.post(
        "/v1/auth/login", json={"studio_slug": studio.slug, "email": member.email, "password": PASSWORD}
    )
    assert old.status_code == 401
    new = await client.post(
        "/v1/auth/login", json={"studio_slug": studio.slug, "email": member.email, "password": temporary}
    )
    assert new.status_code == 200
    assert new.json()["must_change_password"] is True
    audit = await client.get("/v1/audit", headers=studio.owner.headers)
    assert any(e["action"] == "member.password_reset" for e in audit.json()["items"])


async def test_password_reset_is_owner_only_and_stays_in_its_studio(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    other = await helpers.register_studio(client)
    member = await helpers.register_client(client, studio)
    coach, _ = await helpers.create_coach(client, studio)
    url = f"/v1/members/{member.user_id}/reset-password"
    assert (await client.post(url, headers=coach.headers)).status_code == 403
    assert (await client.post(url, headers=member.headers)).status_code == 403
    # Another studio's owner cannot see this client at all.
    assert (await client.post(url, headers=other.owner.headers)).status_code == 404
    # Nor can an owner reset another owner (or themselves) this way.
    own = f"/v1/members/{studio.owner.user_id}/reset-password"
    assert (await client.post(own, headers=studio.owner.headers)).status_code == 404


async def test_no_reset_for_an_account_shared_with_another_studio(client: httpx.AsyncClient) -> None:
    first = await helpers.register_studio(client)
    second = await helpers.register_studio(client)
    member = await helpers.register_client(client, first)
    joined = await client.post(
        "/v1/auth/register",
        json={
            "studio_slug": second.slug,
            "full_name": "Cliente Compartida",
            "email": member.email,
            "password": PASSWORD,
            "accept_privacy": True,
        },
    )
    assert joined.status_code == 201, joined.text
    response = await client.post(f"/v1/members/{member.user_id}/reset-password", headers=first.owner.headers)
    assert response.status_code == 409
