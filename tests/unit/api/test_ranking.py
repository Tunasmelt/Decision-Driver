from datetime import UTC, date, datetime, time
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from howsure.domain.ranking import RankedTask, free_minutes_left, rank

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 30, 14, 0, tzinfo=BERLIN)


def a_task(number: int, **fields) -> RankedTask:
    nothing_set = dict.fromkeys(("due_date", "due_time", "estimate_minutes", "priority"))
    defaults = {"blocked": False, "pinned": False, "created_at": datetime(2026, 12, 1, tzinfo=UTC)}
    return RankedTask(id=UUID(int=number), **nothing_set | defaults | fields)


def order(*tasks: RankedTask) -> list[int]:
    return [task.id.int for task in rank(tasks, now=NOW, free_minutes=60)]


def test_a_time_is_overdue_only_once_it_has_passed():
    at_this_minute = a_task(1, due_date=NOW.date(), due_time=time(14, 0), priority=4)
    a_minute_ago = a_task(2, due_date=NOW.date(), due_time=time(13, 59))
    assert order(at_this_minute, a_minute_ago) == [2, 1]


def test_an_early_time_on_a_later_day_is_not_overdue():
    tomorrow_morning = a_task(1, due_date=date(2026, 12, 31), due_time=time(8, 0))
    today = a_task(2, due_date=NOW.date())
    assert order(tomorrow_morning, today) == [2, 1]


@pytest.mark.parametrize(
    ("clock", "minutes"),
    [
        (time(8, 59), 0),
        (time(9, 0), 480),
        (time(16, 0, 30), 59),
        (time(17, 0), 0),
        (time(20, 0), 0),
    ],
)
def test_free_minutes_run_to_the_end_of_the_working_hours(clock, minutes):
    now = datetime.combine(date(2026, 12, 30), clock, BERLIN)
    assert free_minutes_left(now, time(9), time(17)) == minutes


def test_free_minutes_leave_out_the_hour_that_a_clock_change_skips():
    now = datetime(2026, 3, 29, 1, 0, tzinfo=BERLIN)
    assert free_minutes_left(now, time(0), time(5)) == 180
