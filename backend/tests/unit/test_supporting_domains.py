"""Supporting pure code: notifications, reports, audit, identity, jobs and core helpers."""

from __future__ import annotations

import random
import uuid
from datetime import UTC, date, datetime, time, timedelta
from enum import Enum
from zoneinfo import ZoneInfo

import pytest

from app.core.clock import FrozenClock, SystemClock
from app.core.config import to_asyncpg_url
from app.core.errors import AppError, not_found, status_for
from app.core.idempotency import canonical_json, parse_key, request_hash
from app.core.outbox import backoff
from app.core.pagination import clamp_limit, decode_cursor, encode_cursor
from app.core.rate_limit import LoginLockout, SlidingWindowLimiter
from app.core.security import (
    Principal,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.core.sqlscript import split_sql
from app.modules.audit.domain import diff, to_jsonable
from app.modules.demo.domain import (
    BOOKING_HOURS,
    CLIENTS,
    MAX_LEAD,
    MIN_LEAD,
    RECEPTION_HOURS,
    booking_moment,
    build_profiles,
    class_for_slot,
    demo_email_for,
    latest_within,
    sale_moment,
)
from app.modules.identity.domain import RefreshOutcome, normalize_email, refresh_outcome, validate_password
from app.modules.jobs.domain import JobName, check_secret, parse_job
from app.modules.notifications.domain import format_cop, format_local, render
from app.modules.reports.domain import (
    fill_months,
    heatmap_cells,
    last_months,
    month_start,
    months_ago_start,
    occupancy_rate,
)

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)


# ---------------------------------------------------------------- rule 15: money


def test_rule_15_money_is_integer_cop_formatted_with_dots() -> None:
    assert format_cop(180000) == "$ 180.000"
    assert format_cop(0) == "$ 0"
    assert format_cop(1_250_000) == "$ 1.250.000"


def test_format_local_in_spanish() -> None:
    assert format_local(datetime(2026, 3, 2, 23, 0, tzinfo=UTC), "America/Bogota") == "lunes 2 de marzo, 6:00 p. m."
    assert format_local(datetime(2026, 3, 3, 11, 0, tzinfo=UTC), "America/Bogota") == "martes 3 de marzo, 6:00 a. m."


@pytest.mark.parametrize(
    ("event", "payload"),
    [
        ("booking.confirmed", {"starts_at": NOW.isoformat(), "class_name": "Yoga"}),
        ("booking.cancelled", {"starts_at": NOW, "late": True}),
        ("booking.cancelled", {"starts_at": NOW, "credit_refunded": True}),
        ("booking.cancelled", {"starts_at": NOW}),
        ("waitlist.offered", {"starts_at": NOW, "offer_expires_at": NOW.isoformat()}),
        ("waitlist.expired", {"starts_at": NOW}),
        ("waitlist.closed", {"starts_at": NOW}),
        ("session.cancelled", {"starts_at": NOW}),
        (
            "purchase.created",
            {"package_name": "8 clases", "amount_cop": 140000, "credits": 8, "expires_at": NOW.isoformat()},
        ),
        ("credits.expiring", {"credits": 2, "expires_at": NOW.isoformat()}),
        ("credits.expired", {"credits": 2}),
        ("client.blocked", {"blocked_until": NOW.isoformat(), "no_shows": 3}),
    ],
)
def test_every_event_renders_a_spanish_email(event: str, payload: dict[str, object]) -> None:
    email = render(event, payload, name="Valentina Ríos", studio="Pulso <script>", timezone="America/Bogota")
    assert email is not None
    assert email.body_text.startswith("Hola, Valentina:")
    assert "&lt;script&gt;" in email.body_html  # HTML is escaped
    assert email.template == event


def test_unknown_event_renders_nothing() -> None:
    assert render("something.else", {}, name="A B", studio="S", timezone="America/Bogota") is None


def test_purchase_email_mentions_formatted_price() -> None:
    email = render(
        "purchase.created",
        {"package_name": "8 clases", "amount_cop": 140000, "credits": 8, "expires_at": NOW.isoformat()},
        name="Ana",
        studio="S",
        timezone="UTC",
    )
    assert email is not None and "$ 140.000" in email.body_text


# ---------------------------------------------------------------- reports


def test_last_months_crosses_year_boundary() -> None:
    assert last_months(date(2026, 2, 10), 3) == ["2025-12", "2026-01", "2026-02"]
    assert months_ago_start(date(2026, 2, 10), 11) == date(2025, 3, 1)
    assert month_start(date(2026, 2, 10)) == date(2026, 2, 1)


def test_fill_months_and_heatmap() -> None:
    assert fill_months(["2026-01", "2026-02"], {"2026-02": 5}) == [
        {"month": "2026-01", "amount_cop": 0},
        {"month": "2026-02", "amount_cop": 5},
    ]
    cells = heatmap_cells([(2, 18, 0.91234, 4), (0, 6, 0.5, 2)])
    assert cells[0] == {"weekday": 0, "hour": 6, "occupancy": 0.5, "sessions": 2}
    assert occupancy_rate(3, 12) == 0.25
    assert occupancy_rate(20, 10) == 1.0
    assert occupancy_rate(1, 0) == 0.0


# ---------------------------------------------------------------- audit


class Color(Enum):
    RED = "red"


def test_audit_diff_keeps_changed_keys_and_redacts_secrets() -> None:
    before, after = diff({"a": 1, "b": 2, "password_hash": "x"}, {"a": 1, "b": 3, "password_hash": "y"})
    assert before == {"b": 2}
    assert after == {"b": 3}
    uid = uuid.uuid4()
    assert to_jsonable({"t": time(6, 0), "u": uid, "e": Color.RED, "l": (1, 2), "token": "s"}) == {
        "t": "06:00:00",
        "u": str(uid),
        "e": "red",
        "l": [1, 2],
    }
    assert diff(None, {"x": NOW}) == (None, {"x": NOW.isoformat()})


# ---------------------------------------------------------------- identity


def test_password_policy_and_email_normalisation() -> None:
    validate_password("0123456789")
    for bad in ("short", "x" * 129):
        with pytest.raises(AppError):
            validate_password(bad)
    assert normalize_email("  Ana@Example.COM ") == "ana@example.com"


def test_refresh_outcomes() -> None:
    assert refresh_outcome(revoked_at=NOW, expires_at=NOW + timedelta(days=1), now=NOW) is RefreshOutcome.REUSE_DETECTED
    assert refresh_outcome(revoked_at=None, expires_at=NOW, now=NOW) is RefreshOutcome.EXPIRED
    assert refresh_outcome(revoked_at=None, expires_at=NOW + timedelta(1), now=NOW) is RefreshOutcome.ROTATE


def test_access_token_roundtrip_and_expiry() -> None:
    principal = Principal(uuid.uuid4(), uuid.uuid4(), "coach", must_change_password=True)
    token = create_access_token(principal, "s" * 40, NOW)
    assert decode_access_token(token, "s" * 40, NOW + timedelta(minutes=14)) == principal
    with pytest.raises(AppError):
        decode_access_token(token, "s" * 40, NOW + timedelta(minutes=15))
    with pytest.raises(AppError):
        decode_access_token(token, "t" * 40, NOW)
    with pytest.raises(AppError):
        decode_access_token("garbage", "s" * 40, NOW)


def test_password_hashing() -> None:
    hashed = hash_password("correct-horse-battery")
    assert verify_password("correct-horse-battery", hashed)
    assert not verify_password("wrong-password!", hashed)
    assert not verify_password("anything-at-all", None)
    assert hash_token("a") == hash_token("a") != hash_token("b")


# ---------------------------------------------------------------- jobs, demo


def test_jobs_names_and_secret() -> None:
    assert parse_job("expire-offers") is JobName.EXPIRE_OFFERS
    with pytest.raises(AppError) as exc:
        parse_job("drop-tables")
    assert exc.value.code == "NOT_FOUND"
    check_secret("abc", "abc")
    for bad in (None, "", "abd"):
        with pytest.raises(AppError):
            check_secret(bad, "abc")


def test_demo_data_is_fictitious_and_deterministic() -> None:
    assert len(CLIENTS) >= 60
    assert all(c.email.endswith("@example.com") for c in CLIENTS)
    assert len({c.email for c in CLIENTS}) == len(CLIENTS)
    assert demo_email_for("client") == CLIENTS[0].email
    assert demo_email_for("owner") != demo_email_for("coach")
    assert {class_for_slot(0, i) for i in range(4)} == {0, 1, 2, 3}


# ---------------------------------------------------------------- core helpers


def test_idempotency_hash_is_order_independent() -> None:
    assert canonical_json({"b": 1, "a": [2, 1]}) == '{"a":[2,1],"b":1}'
    assert request_hash("post", "/x", {"a": 1, "b": 2}) == request_hash("POST", "/x", {"b": 2, "a": 1})
    assert request_hash("POST", "/x", {"a": 1}) != request_hash("POST", "/y", {"a": 1})
    key = uuid.uuid4()
    assert parse_key(str(key)) == key
    for bad in (None, "", "not-a-uuid"):
        with pytest.raises(AppError) as exc:
            parse_key(bad)
        assert exc.value.code == "IDEMPOTENCY_KEY_REQUIRED"


def test_cursor_roundtrip_and_limits() -> None:
    rid = uuid.uuid4()
    assert decode_cursor(encode_cursor(NOW, rid)) == (NOW, rid)
    assert decode_cursor(None) is None
    with pytest.raises(AppError):
        decode_cursor("@@@")
    assert clamp_limit(None) == 50
    assert clamp_limit(100) == 100
    with pytest.raises(AppError):
        clamp_limit(101)


def test_rate_limiter_and_lockout() -> None:
    limiter = SlidingWindowLimiter(limit=2, window=timedelta(minutes=1))
    limiter.hit("ip", NOW)
    limiter.hit("ip", NOW)
    with pytest.raises(AppError) as exc:
        limiter.hit("ip", NOW + timedelta(seconds=30))
    assert exc.value.code == "RATE_LIMITED"
    limiter.hit("ip", NOW + timedelta(minutes=1, seconds=1))
    limiter.reset()

    lock = LoginLockout(max_failures=2, lock_for=timedelta(minutes=15))
    key = LoginLockout.key("Pulso", "A@B.com")
    lock.failure(key, NOW)
    lock.check(key, NOW)
    lock.failure(key, NOW)
    with pytest.raises(AppError) as exc:
        lock.check(key, NOW + timedelta(minutes=1))
    assert exc.value.code == "ACCOUNT_LOCKED"
    lock.check(key, NOW + timedelta(minutes=16))
    lock.success(key)
    lock.reset()


def test_errors_and_clock() -> None:
    err = AppError("SESSION_FULL", extra={"waitlist_available": True})
    body = err.to_problem()
    assert body["status"] == 409 and body["code"] == "SESSION_FULL" and body["waitlist_available"] is True
    assert not_found("Thing").status == 404
    assert status_for("IDEMPOTENCY_KEY_REUSED") == 422
    with pytest.raises(ValueError, match="unknown error code"):
        AppError("NOPE")
    clock = FrozenClock(NOW)
    clock.advance(minutes=5)
    assert clock.now() == NOW + timedelta(minutes=5)
    with pytest.raises(ValueError, match="aware datetime"):
        FrozenClock(datetime(2026, 1, 1))
    assert SystemClock().now().tzinfo is not None


def test_backoff_grows_and_caps() -> None:
    assert backoff(1) == timedelta(seconds=5)
    assert backoff(3) == timedelta(seconds=20)
    assert backoff(30) == timedelta(hours=1)


def test_sql_splitter_respects_dollar_quotes_and_comments() -> None:
    script = "CREATE TABLE a (x text DEFAULT ';');\n-- comment; here\nCREATE FUNCTION f() AS $$ SELECT 1; $$;\n"
    assert split_sql(script) == ["CREATE TABLE a (x text DEFAULT ';')", "CREATE FUNCTION f() AS $$ SELECT 1; $$"]


def test_database_url_conversion_for_asyncpg() -> None:
    url, args = to_asyncpg_url("postgresql://u:p@host/db?sslmode=require&channel_binding=require&application_name=x")
    assert url == "postgresql+asyncpg://u:p@host/db?application_name=x"
    assert args == {"ssl": "require"}
    url, args = to_asyncpg_url("postgres://u:p@localhost:5433/db")
    assert url.startswith("postgresql+asyncpg://") and args == {}


def test_demo_client_habits_are_deterministic_and_varied() -> None:
    profiles = build_profiles()
    assert profiles == build_profiles()
    kinds = [p.kind for p in profiles]
    assert kinds.count("demo") == 1 and kinds[0] == "demo"
    assert kinds.count("expiring") == 3 and kinds.count("blocked") == 1
    assert profiles[1].kind == "regular" and profiles[1].left_days_ago is None  # second E2E client
    assert all(p.left_days_ago is None or p.left_days_ago < p.joined_days_ago for p in profiles)
    assert len({p.joined_days_ago for p in profiles}) > 20  # people joined over the months


def test_demo_moments_fall_in_opening_hours() -> None:
    tz = ZoneInfo("America/Bogota")
    rng = random.Random(7)
    late = datetime(2026, 3, 2, 23, 30, tzinfo=tz)
    assert latest_within(late, tz, RECEPTION_HOURS) == datetime(2026, 3, 2, 20, 50, tzinfo=tz)
    early = datetime(2026, 3, 3, 3, 0, tzinfo=tz)
    assert latest_within(early, tz, RECEPTION_HOURS) == datetime(2026, 3, 2, 20, 50, tzinfo=tz)
    starts = datetime(2026, 3, 9, 6, 0, tzinfo=tz)
    floor = starts - timedelta(days=30)
    for _ in range(300):
        booked = booking_moment(starts, not_before=floor, not_after=starts, tz=tz, rng=rng)
        assert booked is not None
        assert MIN_LEAD <= starts - booked <= MAX_LEAD
        assert BOOKING_HOURS[0] <= booked.astimezone(tz).hour < BOOKING_HOURS[1]
        sold = sale_moment(booked, not_before=floor, tz=tz, rng=rng)
        assert floor <= sold < booked
        assert RECEPTION_HOURS[0] <= sold.astimezone(tz).hour < RECEPTION_HOURS[1]
    # Booking closes an hour before class: nothing fits in a window that ends sooner.
    assert booking_moment(starts, not_before=starts - timedelta(minutes=30), not_after=starts, tz=tz, rng=rng) is None


def test_booking_email_says_until_when_it_can_be_cancelled() -> None:
    email = render(
        "booking.confirmed",
        {
            "starts_at": datetime(2026, 3, 3, 11, 0, tzinfo=UTC),
            "late_cancel_from": datetime(2026, 3, 3, 5, 0, tzinfo=UTC),
            "class_name": "Yoga",
        },
        name="Ana",
        studio="S",
        timezone="America/Bogota",
    )
    assert email is not None
    assert "Puedes cancelar sin perder el crédito hasta el martes 3 de marzo, 12:00 a. m." in email.body_text
