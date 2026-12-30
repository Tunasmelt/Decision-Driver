"""The rules for how much AI a user may use, and when they may use it again."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from howsure.ai import usage

NONE, ALL = Decimal(0), Decimal(3)


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


@pytest.mark.parametrize(
    ("zone", "now", "day", "next_day", "month", "next_month"),
    [
        ("UTC", "2026-12-28 10:00", "2026-12-28 00:00", "2026-12-29 00:00", "2026-12-01 00:00", "2027-01-01 00:00"),
        # Already the 1st there, still the 31st in UTC.
        ("Asia/Kolkata", "2026-12-31 19:00", "2026-12-31 18:30", "2027-01-01 18:30", "2026-12-31 18:30", "2027-01-31 18:30"),
        # The day has 23 hours, and the month starts in winter time and ends in summer time.
        ("Europe/Berlin", "2027-03-28 12:00", "2027-03-27 23:00", "2027-03-28 22:00", "2027-02-28 23:00", "2027-03-31 22:00"),
        # The day has 25 hours.
        ("Europe/Berlin", "2026-10-25 12:00", "2026-10-24 22:00", "2026-10-25 23:00", "2026-09-30 22:00", "2026-10-31 23:00"),
        # Clocks skip midnight, so the day starts at 01:00.
        ("Africa/Cairo", "2026-04-24 12:00", "2026-04-23 22:00", "2026-04-24 21:00", "2026-03-31 22:00", "2026-04-30 21:00"),
    ],
)  # fmt: skip
def test_the_day_and_the_month_are_those_of_the_time_zone(zone, now, day, next_day, month, next_month):
    zone = ZoneInfo(zone)
    assert usage.today(at(now), zone) == (at(day), at(next_day))
    assert usage.this_month(at(now), zone) == (at(month), at(next_month))


def test_ai_is_available_below_both_limits():
    for running in (NONE, Decimal(1)):
        now = at("2026-12-28 10:00")
        assert usage.refusal(29, Decimal("2.9999999"), running, now, ZoneInfo("UTC")) is None


def test_while_only_running_calls_reach_the_dollars_ai_is_available_again_when_they_end():
    refusal = usage.refusal(29, Decimal("3.1"), Decimal("0.2"), at("2026-12-28 10:00"), ZoneInfo("UTC"))
    assert refusal == ("An AI call is still running. Try again when it ends.", 60)


@pytest.mark.parametrize(
    ("calls", "dollars", "moment"),
    [(29, "3.2", "January 1"), (30, "3.1", "December 29")],
    ids=["the ended calls used the dollars", "a running call stays one of the 30"],
)
def test_a_running_call_does_not_hide_a_limit_that_stays_when_it_ends(calls, dollars, moment):
    now = at("2026-12-28 10:00")
    refusal = usage.refusal(calls, Decimal(dollars), Decimal("0.2"), now, ZoneInfo("UTC"))
    assert moment in refusal.message


def test_after_30_calls_ai_is_available_again_tomorrow():
    refusal = usage.refusal(30, NONE, NONE, at("2026-12-28 10:00"), ZoneInfo("Asia/Kolkata"))
    assert refusal.retry_after == 8.5 * 60 * 60
    assert "30 AI calls" in refusal.message
    assert "December 29 at 00:00 (Asia/Kolkata)" in refusal.message


def test_after_3_dollars_ai_is_available_again_next_month_also_when_the_calls_are_used_up_too():
    now = at("2026-12-28 10:00")
    for calls in (0, 30):
        refusal = usage.refusal(calls, ALL, NONE, now, ZoneInfo("UTC"))
        assert refusal.retry_after == (3 * 24 + 14) * 60 * 60
        assert "$3" in refusal.message
        assert "January 1 at 00:00 (UTC)" in refusal.message


def test_part_of_a_second_counts_as_a_whole_one():
    now = at("2026-12-28 23:59:58.999999")
    assert usage.refusal(30, NONE, NONE, now, ZoneInfo("UTC")).retry_after == 2
    assert usage.refusal(30, NONE, NONE, now + timedelta(seconds=1), ZoneInfo("UTC")).retry_after == 1
