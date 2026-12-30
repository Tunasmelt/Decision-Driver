"""How much AI a user may use, and when they may use it again. The caller brings the time and what was used."""

import math
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import NamedTuple
from zoneinfo import ZoneInfo

from howsure.ai.adapter import FEATURES

CALLS_A_DAY = 30
DOLLARS_A_MONTH = Decimal(3)
# As long as two calls can last. One that is older and has no end isn't running: the server may have stopped.
LONGEST_RUN = timedelta(seconds=2 * max(feature.timeout for feature in FEATURES.values()))


class Period(NamedTuple):
    """From `start` until just before `end`, both in UTC."""

    start: datetime
    end: datetime


class Refusal(NamedTuple):
    message: str
    retry_after: int  # Seconds.


def _start_of(day: date, zone: ZoneInfo) -> datetime:
    """Where clocks skip midnight, this is the moment they do."""
    return datetime.combine(day, time(), zone).astimezone(UTC)


def today(now: datetime, zone: ZoneInfo) -> Period:
    day = now.astimezone(zone).date()
    return Period(_start_of(day, zone), _start_of(day + timedelta(days=1), zone))


def this_month(now: datetime, zone: ZoneInfo) -> Period:
    first = now.astimezone(zone).date().replace(day=1)
    next_first = (first + timedelta(days=32)).replace(day=1)
    return Period(_start_of(first, zone), _start_of(next_first, zone))


def refusal(
    calls_today: int, dollars_this_month: Decimal, dollars_running: Decimal, now: datetime, zone: ZoneInfo
) -> Refusal | None:
    """Why the next AI call is refused, or None if it is allowed. The month ends no earlier than the day.

    `dollars_running` is the part of the month's dollars that is set aside for calls that are still running.
    They can cost less in the end, but each stays one of the day's calls.
    """
    if dollars_this_month - dollars_running >= DOLLARS_A_MONTH:
        reason, again = (
            f"You have used your ${DOLLARS_A_MONTH} of AI for this month.",
            this_month(now, zone).end,
        )
    elif calls_today >= CALLS_A_DAY:
        reason, again = f"You have used your {CALLS_A_DAY} AI calls for today.", today(now, zone).end
    elif dollars_this_month >= DOLLARS_A_MONTH:
        message = "An AI call is still running. Try again when it ends."
        return Refusal(message, math.ceil(LONGEST_RUN.total_seconds()))
    else:
        return None
    local = again.astimezone(zone)
    moment = f"{local:%B} {local.day} at {local:%H:%M} ({zone.key})"
    whole_seconds = -((now - again) // timedelta(seconds=1))
    return Refusal(f"{reason} AI is available again on {moment}.", whole_seconds)
