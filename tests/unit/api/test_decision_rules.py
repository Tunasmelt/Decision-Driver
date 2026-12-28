from datetime import date
from fractions import Fraction

import pytest
from howsure.flows import decisions
from howsure.flows.decisions import DecisionRuleError


def test_fields_are_cleaned_and_dates_understood():
    fields = {
        "title": "  Where to live ",
        "objective": " Choose well.\nNo regrets ",
        "deadline": "2031-03-10",
        "category": "work",
        "importance": "low",
        "reversibility": "one-way",
        "wait_option": False,
        "description": " \n",
        "rough_cost": " 900 a month",
        "weight": 5,
    }

    assert decisions.checked_fields(fields) == fields | {
        "title": "Where to live",
        "objective": "Choose well.\nNo regrets",
        "deadline": date(2031, 3, 10),
        "description": None,
        "rough_cost": "900 a month",
    }


def test_null_clears_the_optional_fields():
    cleared = dict.fromkeys(
        ("deadline", "category", "importance", "reversibility", "description", "rough_cost", "rough_time")
    )
    assert decisions.checked_fields(cleared) == cleared


@pytest.mark.parametrize(
    ("field", "most"),
    [
        ("title", 200),
        ("name", 200),
        ("rough_cost", 200),
        ("rough_time", 200),
        ("description", 2000),
        ("objective", 4000),
        ("text", 1000),
    ],
)
def test_text_can_be_as_long_as_its_limit_and_no_longer(field, most):
    assert decisions.checked_fields({field: "x" * most}) == {field: "x" * most}
    with pytest.raises(DecisionRuleError) as refused:
        decisions.checked_fields({field: "x" * (most + 1)})
    assert f"{most:,}" in str(refused.value)


@pytest.mark.parametrize(
    "fields",
    [
        {"title": None},
        {"title": "  "},
        {"title": "a\x00b"},
        {"objective": None},
        {"objective": "\n"},
        {"name": None},
        {"name": ""},
        {"text": None},
        {"text": " "},
        {"description": "a\x00b"},
        {"deadline": ""},
        {"deadline": "10.03.2031"},
        {"deadline": "20310310"},
        {"deadline": "2031-02-30"},
        {"category": "Work"},
        {"importance": "highest"},
        {"reversibility": ""},
        {"likelihood": "certain"},
        {"impact": "certain"},
        {"wait_option": None},
        {"weight": None},
        {"weight": 0},
        {"weight": 6},
        {"score": 0},
        {"score": 6},
    ],
)
def test_wrong_values_are_refused_with_a_sentence(fields):
    with pytest.raises(DecisionRuleError) as refused:
        decisions.checked_fields(fields)
    assert len(str(refused.value).split()) > 2


def test_an_option_score_is_shown_with_one_decimal_and_halves_go_up():
    assert decisions.shown_option_score(None) is None
    assert decisions.shown_option_score(Fraction(65)) == 65
    assert decisions.shown_option_score(Fraction(560, 9)) == 62.2
    assert decisions.shown_option_score(Fraction(325, 4)) == 81.3
