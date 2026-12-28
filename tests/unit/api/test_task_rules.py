from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from howsure.flows import tasks
from howsure.flows.tasks import TaskRuleError


def test_fields_are_cleaned_and_dates_understood():
    fields = {
        "title": "  Book the venue ",
        "notes": "  indented\n",
        "category": " Events ",
        "due_date": "2026-12-30",
        "due_time": "15:00",
        "blocked_by": None,
    }

    assert tasks.checked_fields(fields) == {
        "title": "Book the venue",
        "notes": "  indented\n",
        "category": "Events",
        "due_date": date(2026, 12, 30),
        "due_time": time(15, 0),
        "blocked_by": [],
    }


def test_blank_text_and_null_both_clear_a_field():
    blank = {"notes": " \n", "category": " "}
    cleared = dict.fromkeys(("notes", "category", "due_date", "due_time", "estimate_minutes", "priority"))
    assert tasks.checked_fields(blank) == {"notes": None, "category": None}
    assert tasks.checked_fields(cleared) == cleared


@pytest.mark.parametrize(
    "fields",
    [
        {"title": None},
        {"title": "  "},
        {"title": "a\x00b"},
        {"notes": "a\x00b"},
        {"category": "a\x00b"},
        {"due_date": "30.12.2026"},
        {"due_date": "20261230"},
        {"due_date": "2026-02-30"},
        {"due_date": "0001-01-01"},
        {"due_date": "9999-12-31"},
        {"due_time": "24:00"},
        {"due_time": "9:00"},
        {"estimate_minutes": 0},
        {"estimate_minutes": 2**31},
        {"priority": 0},
        {"priority": 5},
        {"status": None},
        {"pinned": None},
    ],
)
def test_wrong_values_are_refused_with_a_sentence(fields):
    with pytest.raises(TaskRuleError) as refused:
        tasks.checked_fields(fields)
    assert len(str(refused.value).split()) > 2


def test_a_due_time_is_stored_as_one_moment_and_a_date_alone_as_a_date():
    india = ZoneInfo("Asia/Kolkata")
    day = date(2031, 3, 10)

    moment = tasks.due_columns(day, time(2, 30), india)
    assert moment == {"due_date": None, "due_at": datetime(2031, 3, 9, 21, 0, tzinfo=UTC)}
    assert tasks.due_in_zone(moment, india) == (day, time(2, 30))

    plain = tasks.due_columns(day, None, india)
    assert plain == {"due_date": day, "due_at": None}
    assert tasks.due_in_zone(plain, india) == (day, None)

    nothing = tasks.due_columns(None, None, india)
    assert tasks.due_in_zone(nothing, india) == (None, None)


def test_a_due_time_needs_a_date():
    with pytest.raises(TaskRuleError):
        tasks.due_columns(None, time(9, 0), ZoneInfo("UTC"))
