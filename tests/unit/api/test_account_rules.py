from datetime import time

import pytest
from howsure.flows import account
from howsure.flows.account import AccountRuleError


def test_changes_are_cleaned_and_times_understood():
    changes = {"name": "  Robin Vale ", "time_zone": "Asia/Kolkata", "work_start": "08:30"}

    assert account.checked_changes(changes) == {
        "name": "Robin Vale",
        "time_zone": "Asia/Kolkata",
        "work_start": time(8, 30),
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"name": None},
        {"name": ""},
        {"name": "   "},
        {"name": "a\x00b"},
        {"time_zone": None},
        {"time_zone": "Mars/Olympus_Mons"},
        {"time_zone": "../etc/passwd"},
        {"time_zone": "localtime"},
        {"language": None},
        {"work_start": None},
        {"work_start": "9:00"},
        {"work_start": "24:00"},
        {"work_end": "17:60"},
        {"work_end": "17:00\n"},
    ],
)
def test_wrong_values_are_refused_with_a_sentence(changes):
    with pytest.raises(AccountRuleError) as refused:
        account.checked_changes(changes)
    assert len(str(refused.value).split()) > 2


def test_working_hours_must_end_after_they_start():
    account.check_working_hours(time(9), time(9, 1))
    for start, end in ((time(9), time(9)), (time(17), time(9))):
        with pytest.raises(AccountRuleError):
            account.check_working_hours(start, end)


def test_emails_match_whatever_the_case_and_outer_spaces():
    assert account.same_email(" Robin@Example.com ", "robin@example.com")
    assert not account.same_email("robin@example.co", "robin@example.com")
    assert not account.same_email("", "robin@example.com")
