from __future__ import annotations

import uuid

import httpx

from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.db import Database
from app.main import create_app
from tests import helpers
from tests.helpers import PASSWORD


def refresh_cookie(value: str) -> dict[str, str]:
    return {"Cookie": f"aforo_refresh={value}"}


async def test_register_studio_returns_session_and_cookie(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client, slug="mi-estudio")
    assert studio.owner.role == "owner"
    assert studio.owner.refresh_cookie
    me = await client.get("/v1/me", headers=studio.owner.headers)
    assert me.status_code == 200
    assert me.json()["studio"]["slug"] == "mi-estudio"


async def test_register_studio_rejects_taken_slug_and_email(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client, slug="repetido")
    again = await client.post(
        "/v1/auth/register-studio",
        json={
            "studio_name": "Otro",
            "studio_slug": "repetido",
            "owner": {"full_name": "Otra Persona", "email": "otra@example.com", "password": PASSWORD},
        },
    )
    assert again.status_code == 409 and again.json()["code"] == "CONFLICT"
    same_email = await client.post(
        "/v1/auth/register-studio",
        json={
            "studio_name": "Otro",
            "studio_slug": "otro-slug",
            "owner": {"full_name": "Otra Persona", "email": studio.owner.email, "password": PASSWORD},
        },
    )
    assert same_email.status_code == 409 and same_email.json()["code"] == "EMAIL_TAKEN"


async def test_validation_errors_are_problem_json(client: httpx.AsyncClient) -> None:
    response = await client.post("/v1/auth/register-studio", json={"studio_slug": "X", "extra": 1})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR" and body["errors"]


async def test_short_password_rejected(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    response = await client.post(
        "/v1/auth/register",
        json={
            "studio_slug": studio.slug,
            "full_name": "Ana Pérez",
            "email": "ana@example.com",
            "password": "short",
            "accept_privacy": True,
        },
    )
    assert response.status_code == 422


async def test_register_client_requires_privacy_consent(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    response = await client.post(
        "/v1/auth/register",
        json={
            "studio_slug": studio.slug,
            "full_name": "Ana Pérez",
            "email": "ana@example.com",
            "password": PASSWORD,
            "accept_privacy": False,
        },
    )
    assert response.status_code == 422


async def test_existing_account_joins_second_studio_with_correct_password(client: httpx.AsyncClient) -> None:
    a = await helpers.register_studio(client)
    b = await helpers.register_studio(client)
    person = await helpers.register_client(client, a)
    payload = {
        "studio_slug": b.slug,
        "full_name": "X Y",
        "email": person.email,
        "password": "wrong-password-1",
        "accept_privacy": True,
    }
    wrong = await client.post("/v1/auth/register", json=payload)
    assert wrong.status_code == 409 and wrong.json()["code"] == "EMAIL_TAKEN"
    joined = await client.post("/v1/auth/register", json={**payload, "password": PASSWORD})
    assert joined.status_code == 201
    assert joined.json()["user"]["id"] == str(person.user_id)
    twice = await client.post("/v1/auth/register", json={**payload, "studio_slug": a.slug, "password": PASSWORD})
    assert twice.json()["code"] == "EMAIL_TAKEN"


async def test_register_client_unknown_studio_is_404(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/v1/auth/register",
        json={
            "studio_slug": "no-existe",
            "full_name": "Ana Pérez",
            "email": "ana@example.com",
            "password": PASSWORD,
            "accept_privacy": True,
        },
    )
    assert response.status_code == 404


async def test_login_is_scoped_by_studio_and_does_not_reveal_email(client: httpx.AsyncClient) -> None:
    a = await helpers.register_studio(client)
    b = await helpers.register_studio(client)
    person = await helpers.register_client(client, a)
    ok = await client.post("/v1/auth/login", json={"studio_slug": a.slug, "email": person.email, "password": PASSWORD})
    assert ok.status_code == 200
    other_studio = await client.post(
        "/v1/auth/login", json={"studio_slug": b.slug, "email": person.email, "password": PASSWORD}
    )
    unknown = await client.post(
        "/v1/auth/login", json={"studio_slug": a.slug, "email": "nadie@example.com", "password": PASSWORD}
    )
    no_studio = await client.post(
        "/v1/auth/login", json={"studio_slug": "nope-nope", "email": person.email, "password": PASSWORD}
    )
    for response in (other_studio, unknown, no_studio):
        assert response.status_code == 401
        assert response.json()["detail"] == other_studio.json()["detail"]
        assert response.json()["code"] == "INVALID_CREDENTIALS"


async def test_lockout_after_five_failures(client: httpx.AsyncClient, clock: FrozenClock) -> None:
    studio = await helpers.register_studio(client)
    person = await helpers.register_client(client, studio)
    bad = {"studio_slug": studio.slug, "email": person.email, "password": "not-the-password"}
    for _ in range(5):
        assert (await client.post("/v1/auth/login", json=bad)).status_code == 401
    locked = await client.post("/v1/auth/login", json={**bad, "password": PASSWORD})
    assert locked.status_code == 423 and locked.json()["code"] == "ACCOUNT_LOCKED"
    clock.advance(minutes=16)
    assert (await client.post("/v1/auth/login", json={**bad, "password": PASSWORD})).status_code == 200


async def test_rate_limit_ten_per_minute_per_ip(client: httpx.AsyncClient, clock: FrozenClock) -> None:
    # Different emails each time so the per-account lockout never kicks in: only the IP limit applies.
    def body(i: int) -> dict[str, str]:
        return {"studio_slug": "nope-nope", "email": f"a{i}@example.com", "password": "whatever-pass"}

    codes = [(await client.post("/v1/auth/login", json=body(i))).status_code for i in range(11)]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429
    clock.advance(minutes=1, seconds=1)
    assert (await client.post("/v1/auth/login", json=body(99))).status_code == 401


def test_auth_rate_limit_is_configurable(settings: Settings, clock: FrozenClock, db: Database) -> None:
    default = create_app(settings, clock=clock, db=db, start_dispatcher=False)
    assert default.state.auth_limiter.limit == 10
    relaxed = settings.model_copy(update={"auth_rate_limit_per_minute": 500})
    app = create_app(relaxed, clock=clock, db=db, start_dispatcher=False)
    assert app.state.auth_limiter.limit == 500


async def test_refresh_rotates_and_detects_reuse(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    first = studio.owner.refresh_cookie
    assert first
    r1 = await client.post("/v1/auth/refresh", headers=refresh_cookie(first))
    assert r1.status_code == 200
    second = r1.cookies.get("aforo_refresh")
    assert second and second != first
    # Reusing the rotated token revokes the whole family.
    reuse = await client.post("/v1/auth/refresh", headers=refresh_cookie(first))
    assert reuse.status_code == 401
    assert "reuse" in reuse.json()["detail"].lower()
    after = await client.post("/v1/auth/refresh", headers=refresh_cookie(second))
    assert after.status_code == 401


async def test_refresh_without_or_with_unknown_cookie(client: httpx.AsyncClient) -> None:
    assert (await client.post("/v1/auth/refresh")).status_code == 401
    assert (await client.post("/v1/auth/refresh", headers=refresh_cookie("x" * 40))).status_code == 401


async def test_session_hint_cookie_follows_the_refresh_cookie(client: httpx.AsyncClient) -> None:
    """The web app reads `aforo_session` to skip /refresh for anonymous visitors (no 401 in the console)."""
    response = await client.post(
        "/v1/auth/register-studio",
        json={
            "studio_name": "Hint",
            "studio_slug": "hint-studio",
            "owner": {"full_name": "Owner", "email": "hint@example.com", "password": helpers.PASSWORD},
        },
    )
    assert response.status_code == 201, response.text
    set_cookies = response.headers.get_list("set-cookie")
    hint = next(c for c in set_cookies if c.startswith("aforo_session="))
    assert "aforo_session=1" in hint
    assert "Path=/;" in hint or hint.endswith("Path=/")
    assert "httponly" not in hint.lower()
    refresh = next(c for c in set_cookies if c.startswith("aforo_refresh="))
    assert "httponly" in refresh.lower()


def _cleared(response: httpx.Response) -> set[str]:
    return {
        c.split("=", 1)[0]
        for c in response.headers.get_list("set-cookie")
        if "max-age=0" in c.lower() or "expires=thu, 01 jan 1970" in c.lower()
    }


async def test_failed_refresh_and_logout_clear_both_cookies(client: httpx.AsyncClient) -> None:
    rejected = await client.post("/v1/auth/refresh", headers=refresh_cookie("x" * 40))
    assert rejected.status_code == 401
    assert _cleared(rejected) == {"aforo_refresh", "aforo_session"}
    out = await client.post("/v1/auth/logout")
    assert _cleared(out) == {"aforo_refresh", "aforo_session"}


async def test_refresh_token_expires(client: httpx.AsyncClient, clock: FrozenClock) -> None:
    studio = await helpers.register_studio(client)
    clock.advance(days=15)
    response = await client.post("/v1/auth/refresh", headers=refresh_cookie(studio.owner.refresh_cookie or ""))
    assert response.status_code == 401


async def test_logout_revokes_refresh(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    cookie = studio.owner.refresh_cookie or ""
    out = await client.post("/v1/auth/logout", headers=refresh_cookie(cookie))
    assert out.status_code == 204
    assert (await client.post("/v1/auth/refresh", headers=refresh_cookie(cookie))).status_code == 401
    assert (await client.post("/v1/auth/logout")).status_code == 204
    assert (await client.post("/v1/auth/logout", headers=refresh_cookie("unknown"))).status_code == 204


async def test_access_token_expires_after_15_minutes(client: httpx.AsyncClient, clock: FrozenClock) -> None:
    studio = await helpers.register_studio(client)
    clock.advance(minutes=16)
    response = await client.get("/v1/me", headers=studio.owner.headers)
    assert response.status_code == 401 and response.json()["code"] == "UNAUTHENTICATED"
    assert (await client.get("/v1/me")).status_code == 401


async def test_coach_must_change_temporary_password(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    coach, temp = await helpers.create_coach(client, studio)
    blocked = await client.get("/v1/clients", headers=coach.headers)
    assert blocked.status_code == 403 and blocked.json()["password_change_required"] is True
    assert (await client.get("/v1/me", headers=coach.headers)).json()["must_change_password"] is True
    wrong = await client.post(
        "/v1/auth/change-password",
        headers=coach.headers,
        json={"current_password": "nope-nope-nope", "new_password": "a-new-password-1"},
    )
    assert wrong.status_code == 401
    same = await client.post(
        "/v1/auth/change-password", headers=coach.headers, json={"current_password": temp, "new_password": temp + "x"}
    )
    assert same.status_code == 200
    new_headers = {"Authorization": f"Bearer {same.json()['access_token']}"}
    assert (await client.get("/v1/clients", headers=new_headers)).status_code == 200
    repeat = await client.post(
        "/v1/auth/change-password",
        headers=new_headers,
        json={"current_password": temp + "x", "new_password": temp + "x"},
    )
    assert repeat.status_code == 422


async def test_roles_are_enforced(client: httpx.AsyncClient) -> None:
    studio = await helpers.register_studio(client)
    person = await helpers.register_client(client, studio)
    forbidden = await client.post(
        "/v1/packages", headers=person.headers, json={"name": "Hack", "credits": 1, "validity_days": 1, "price_cop": 0}
    )
    assert forbidden.status_code == 403 and forbidden.json()["code"] == "FORBIDDEN"
    assert (
        await client.post(
            "/v1/bookings", headers={**studio.owner.headers, **helpers_key()}, json={"session_id": str(uuid.uuid4())}
        )
    ).status_code == 403


def helpers_key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def test_unknown_route_is_problem_json(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/nope")
    assert response.status_code == 404 and response.json()["code"] == "NOT_FOUND"
    method = await client.put("/health")
    assert method.status_code == 405
