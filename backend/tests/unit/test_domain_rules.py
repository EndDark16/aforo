"""Pure domain rules (section 5). Test names carry the rule number."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.core.errors import AppError
from app.modules.attendance.domain import (
    block_until_after_no_show,
    close_due_at,
    is_close_due,
    no_show_window_start,
    unmarked_outcome,
)
from app.modules.bookings import domain as bdomain
from app.modules.bookings.domain import BookingStatus
from app.modules.catalog.domain import TemplateSpec, expand_templates, from_day_start, local_to_utc, validate_weeks
from app.modules.credits.domain import (
    LotView,
    courtesy_expiry,
    end_of_local_day,
    is_lot_live,
    live_balance,
    lot_expires_at,
    pick_lot,
)
from app.modules.studios.domain import StudioPolicies, is_valid_slug, is_valid_timezone, load_policies
from app.modules.waitlist import domain as wdomain
from app.modules.waitlist.domain import WaitlistStatus

P = StudioPolicies()
NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)
BOG = "America/Bogota"


def lot(remaining: int, expires_in_days: float, created_minutes: int = 0) -> LotView:
    return LotView(
        id=uuid.uuid4(),
        remaining=remaining,
        expires_at=NOW + timedelta(days=expires_in_days),
        created_at=NOW - timedelta(days=10) + timedelta(minutes=created_minutes),
    )


# ---------------------------------------------------------------- rule 1 / 8: offers keep the seat


def test_rule_01_offer_deadline_never_after_booking_close() -> None:
    starts = NOW + timedelta(minutes=70)
    # TTL 30 min would end at +30; booking closes at +10 -> the earlier wins.
    assert wdomain.offer_expires_at(starts, NOW, P) == starts - timedelta(minutes=60)


# ---------------------------------------------------------------- rule 3: FIFO by expiry


def test_rule_03_pick_lot_takes_the_live_lot_that_expires_first() -> None:
    later, sooner = lot(5, 20), lot(1, 3)
    assert pick_lot([later, sooner], NOW) == sooner


def test_rule_03_pick_lot_ties_broken_by_creation() -> None:
    a = lot(2, 5, created_minutes=10)
    b = lot(2, 5, created_minutes=1)
    assert pick_lot([a, b], NOW) == b


def test_rule_03_pick_lot_skips_expired_and_empty_lots() -> None:
    assert pick_lot([lot(3, -1), lot(0, 9)], NOW) is None
    assert live_balance([lot(3, -1), lot(2, 9), lot(1, 1)], NOW) == 3


# ---------------------------------------------------------------- rule 5/6: cancellations


def test_rule_05_cancellation_is_on_time_at_exactly_the_cutoff() -> None:
    starts = NOW + timedelta(hours=P.cancel_cutoff_hours)
    assert bdomain.is_on_time_cancellation(starts, NOW, P)
    assert bdomain.cancellation_status(starts, NOW, P) is BookingStatus.CANCELLED


def test_rule_06_cancellation_inside_cutoff_is_late() -> None:
    starts = NOW + timedelta(hours=P.cancel_cutoff_hours) - timedelta(seconds=1)
    assert bdomain.cancellation_status(starts, NOW, P) is BookingStatus.CANCELLED_LATE


# ---------------------------------------------------------------- rule 7: no-show block


def test_rule_07_block_after_reaching_limit() -> None:
    until = block_until_after_no_show(no_shows_in_window=3, now=NOW, policies=P)
    assert until == NOW + timedelta(days=7)
    assert block_until_after_no_show(no_shows_in_window=2, now=NOW, policies=P) is None


def test_rule_07_block_disabled_never_blocks() -> None:
    off = StudioPolicies(block_enabled=False)
    assert block_until_after_no_show(no_shows_in_window=99, now=NOW, policies=off) is None


def test_rule_07_blocked_client_cannot_book() -> None:
    with pytest.raises(AppError) as exc:
        bdomain.ensure_client_not_blocked(NOW + timedelta(hours=1), NOW)
    assert exc.value.code == "CLIENT_BLOCKED"
    bdomain.ensure_client_not_blocked(NOW - timedelta(seconds=1), NOW)
    bdomain.ensure_client_not_blocked(None, NOW)


def test_rule_07_window_start() -> None:
    assert no_show_window_start(NOW, P) == NOW - timedelta(days=30)


# ---------------------------------------------------------------- rule 8: waitlist timing and states


def test_rule_08_offer_uses_ttl_when_there_is_time() -> None:
    starts = NOW + timedelta(days=1)
    assert wdomain.offer_expires_at(starts, NOW, P) == NOW + timedelta(minutes=30)


def test_rule_08_no_useful_time_inside_booking_close() -> None:
    starts = NOW + timedelta(minutes=60)
    assert not wdomain.has_useful_time(starts, NOW, P)
    assert wdomain.has_useful_time(starts + timedelta(seconds=1), NOW, P)


def test_rule_08_offer_liveness() -> None:
    assert wdomain.is_offer_live("offered", NOW + timedelta(seconds=1), NOW)
    assert not wdomain.is_offer_live("offered", NOW, NOW)
    assert not wdomain.is_offer_live("waiting", NOW + timedelta(days=1), NOW)
    assert not wdomain.is_offer_live("offered", None, NOW)


@pytest.mark.parametrize(
    ("current", "target", "ok"),
    [
        (WaitlistStatus.WAITING, WaitlistStatus.OFFERED, True),
        (WaitlistStatus.WAITING, WaitlistStatus.LEFT, True),
        (WaitlistStatus.OFFERED, WaitlistStatus.ACCEPTED, True),
        (WaitlistStatus.OFFERED, WaitlistStatus.EXPIRED, True),
        (WaitlistStatus.OFFERED, WaitlistStatus.LEFT, True),
        (WaitlistStatus.WAITING, WaitlistStatus.ACCEPTED, False),
        (WaitlistStatus.ACCEPTED, WaitlistStatus.LEFT, False),
        (WaitlistStatus.EXPIRED, WaitlistStatus.OFFERED, False),
        (WaitlistStatus.LEFT, WaitlistStatus.WAITING, False),
    ],
)
def test_rule_08_waitlist_state_machine(current: WaitlistStatus, target: WaitlistStatus, ok: bool) -> None:
    assert wdomain.can_transition(current, target) is ok
    if ok:
        wdomain.ensure_transition(current, target)
    else:
        with pytest.raises(AppError) as exc:
            wdomain.ensure_transition(current, target)
        assert exc.value.code == "INVALID_STATE_TRANSITION"


# ---------------------------------------------------------------- rule 9: booking window


def test_rule_09_window_bounds() -> None:
    starts = NOW + timedelta(days=3)
    opens, closes = bdomain.booking_window(starts, P)
    assert opens == starts - timedelta(days=7)
    assert closes == starts - timedelta(minutes=60)
    assert bdomain.is_within_booking_window(starts, opens, P)
    assert not bdomain.is_within_booking_window(starts, closes, P)
    assert not bdomain.is_within_booking_window(starts, opens - timedelta(seconds=1), P)


def test_rule_09_only_scheduled_sessions_are_bookable() -> None:
    starts = NOW + timedelta(days=1)
    with pytest.raises(AppError) as exc:
        bdomain.ensure_bookable(status="cancelled", starts_at=starts, now=NOW, policies=P)
    assert exc.value.code == "SESSION_NOT_BOOKABLE"
    with pytest.raises(AppError) as exc:
        bdomain.ensure_bookable(status="scheduled", starts_at=NOW + timedelta(days=9), now=NOW, policies=P)
    assert exc.value.code == "BOOKING_WINDOW_CLOSED"
    bdomain.ensure_bookable(status="scheduled", starts_at=starts, now=NOW, policies=P)


# ---------------------------------------------------------------- rule 10: expiry at local end of day


def test_rule_10_lot_expires_end_of_local_day() -> None:
    # 2 March 2026 23:30 in Bogotá is already 3 March in UTC: the local date must be used.
    purchased = datetime(2026, 3, 3, 4, 30, tzinfo=UTC)
    expires = lot_expires_at(purchased, 30, BOG)
    assert expires == datetime(2026, 4, 1, 23, 59, 59, tzinfo=UTC) + timedelta(hours=5)


def test_rule_10_lot_expiry_respects_dst_zones() -> None:
    # Madrid switches to summer time on 29 March 2026.
    expires = lot_expires_at(datetime(2026, 3, 1, 10, 0, tzinfo=UTC), 30, "Europe/Madrid")
    assert expires == datetime(2026, 3, 31, 21, 59, 59, tzinfo=UTC)


def test_rule_10_lot_validity_must_be_positive() -> None:
    with pytest.raises(ValueError, match="validity_days"):
        lot_expires_at(NOW, 0, BOG)


def test_rule_10_lot_liveness_is_strict() -> None:
    assert is_lot_live(NOW + timedelta(seconds=1), NOW)
    assert not is_lot_live(NOW, NOW)


# ---------------------------------------------------------------- rule 13: closing


def test_rule_13_unmarked_outcome_depends_on_attendance_taken() -> None:
    assert unmarked_outcome(True) == "no_show"
    assert unmarked_outcome(False) == "attended"


def test_rule_13_close_due_after_configured_minutes() -> None:
    ends = NOW - timedelta(minutes=120)
    assert close_due_at(ends, P) == NOW
    assert is_close_due(ends, NOW, P)
    assert not is_close_due(ends + timedelta(seconds=1), NOW, P)


# ---------------------------------------------------------------- rule 14: courtesy expiry


def test_rule_14_courtesy_expiry_extends_to_end_of_next_local_day() -> None:
    expired = NOW - timedelta(days=2)
    revived = courtesy_expiry(expired, NOW, BOG)
    assert revived == end_of_local_day(date(2026, 3, 3), BOG)
    later = NOW + timedelta(days=10)
    assert courtesy_expiry(later, NOW, BOG) == later


# ---------------------------------------------------------------- rule 16: time handling


def test_rule_16_schedule_expansion_converts_local_to_utc() -> None:
    tpl = TemplateSpec(uuid.uuid4(), uuid.uuid4(), 0, time(18, 0), 45, 12, None)
    occ = expand_templates([tpl], from_day=date(2026, 3, 2), weeks=2, timezone=BOG, not_before=NOW)
    assert [o.starts_at for o in occ] == [
        datetime(2026, 3, 2, 23, 0, tzinfo=UTC),
        datetime(2026, 3, 9, 23, 0, tzinfo=UTC),
    ]
    assert occ[0].ends_at - occ[0].starts_at == timedelta(minutes=45)


def test_rule_16_schedule_expansion_skips_past_and_other_weekdays() -> None:
    monday_6am = TemplateSpec(uuid.uuid4(), uuid.uuid4(), 0, time(6, 0), 60, 5, None)
    tuesday = TemplateSpec(uuid.uuid4(), uuid.uuid4(), 1, time(6, 0), 60, 5, None)
    occ = expand_templates([monday_6am, tuesday], from_day=date(2026, 3, 2), weeks=1, timezone=BOG, not_before=NOW)
    assert [o.template_id for o in occ] == [tuesday.id]


def test_rule_16_dst_gap_moves_forward_and_overlap_takes_first() -> None:
    # New York: 8 March 2026 02:30 does not exist; 1 November 01:30 happens twice.
    gap = local_to_utc(date(2026, 3, 8), time(2, 30), "America/New_York")
    assert gap == datetime(2026, 3, 8, 7, 30, tzinfo=UTC)
    overlap = local_to_utc(date(2026, 11, 1), time(1, 30), "America/New_York")
    assert overlap == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)
    assert from_day_start(date(2026, 3, 2), BOG) == datetime(2026, 3, 2, 5, 0, tzinfo=UTC)


def test_rule_16_generate_weeks_bounds() -> None:
    validate_weeks(1)
    validate_weeks(8)
    for weeks in (0, 9):
        with pytest.raises(AppError):
            validate_weeks(weeks)


# ---------------------------------------------------------------- booking state machine


@pytest.mark.parametrize(
    ("current", "target", "ok"),
    [
        (BookingStatus.CONFIRMED, BookingStatus.CANCELLED, True),
        (BookingStatus.CONFIRMED, BookingStatus.CANCELLED_LATE, True),
        (BookingStatus.CONFIRMED, BookingStatus.ATTENDED, True),
        (BookingStatus.CONFIRMED, BookingStatus.NO_SHOW, True),
        (BookingStatus.ATTENDED, BookingStatus.NO_SHOW, True),
        (BookingStatus.NO_SHOW, BookingStatus.ATTENDED, True),
        (BookingStatus.NO_SHOW, BookingStatus.CANCELLED_BY_STUDIO, True),
        (BookingStatus.CANCELLED, BookingStatus.CONFIRMED, False),
        (BookingStatus.CANCELLED_LATE, BookingStatus.ATTENDED, False),
        (BookingStatus.CANCELLED_BY_STUDIO, BookingStatus.CONFIRMED, False),
        (BookingStatus.ATTENDED, BookingStatus.CANCELLED, False),
    ],
)
def test_booking_state_machine(current: BookingStatus, target: BookingStatus, ok: bool) -> None:
    assert bdomain.can_transition(current, target) is ok
    if not ok:
        with pytest.raises(AppError):
            bdomain.ensure_transition(current, target)


# ---------------------------------------------------------------- policies


def test_policies_defaults_and_partial_storage() -> None:
    assert load_policies(None) == StudioPolicies()
    assert load_policies({"cancel_cutoff_hours": 2}).cancel_cutoff_hours == 2
    with pytest.raises(ValueError, match="Extra inputs"):
        load_policies({"unknown": 1})
    with pytest.raises(ValueError, match="greater than or equal"):
        load_policies({"offer_ttl_minutes": 1})


def test_slug_and_timezone_validation() -> None:
    assert is_valid_slug("pulso-demo")
    assert not is_valid_slug("Pulso")
    assert not is_valid_slug("ab")
    assert is_valid_timezone("America/Bogota")
    assert not is_valid_timezone("Mars/Olympus")
