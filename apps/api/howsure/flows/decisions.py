"""Use cases for Decisions: their Options, Criteria, Scoring Matrix, result and analysis."""

import math
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date
from fractions import Fraction
from typing import Any
from uuid import UUID

from howsure.domain import scoring
from howsure.flows import account
from howsure.flows.tasks import CALENDAR_DATE
from howsure.store import account as account_store
from howsure.store import db
from howsure.store import decisions as store

MOST_OPTIONS = 6
MOST_CRITERIA = 20
WAIT_NAME = "Do nothing / wait"
LEVELS = ("low", "medium", "high")
CHOICES = {
    "category": ("work", "money", "personal", "people", "other"),
    "importance": LEVELS,
    "reversibility": ("easy", "hard", "one-way"),
    "likelihood": LEVELS,
    "impact": LEVELS,
}
# The most characters of each text, because it goes to the AI.
LONGEST = {
    "title": 200,
    "objective": 4000,
    "name": 200,
    "description": 2000,
    "rough_cost": 200,
    "rough_time": 200,
    "text": 1000,
}
NEEDED = {
    "title": "Enter a title for the Decision.",
    "objective": "Enter an objective for the Decision.",
    "name": "Enter a name for it.",
    "text": "Enter a text for the item.",
}


class DecisionRuleError(Exception):
    """The request breaks a rule. The message is a sentence for the user."""


class DecisionNotFoundError(Exception):
    """The user has no such Decision, or it has no such part. The message is a sentence for the user."""


# Fields


def _in_words(field: str) -> str:
    return field.replace("_", " ")


def _text(field: str, value: str | None) -> str | None:
    text = (value or "").strip()
    if not text and field in NEEDED:
        raise DecisionRuleError(NEEDED[field])
    if "\x00" in text:
        raise DecisionRuleError(f"The {_in_words(field)} holds a character that can't be saved.")
    if len(text) > LONGEST[field]:
        raise DecisionRuleError(f"The {_in_words(field)} can have {LONGEST[field]:,} characters at most.")
    return text or None


def _deadline(value: str) -> date:
    try:
        if CALENDAR_DATE.fullmatch(value):
            return date.fromisoformat(value)
    except ValueError:
        pass  # A day that the calendar doesn't have.
    raise DecisionRuleError("The deadline must be a date such as 2026-12-30.")


def checked_fields(fields: dict[str, Any]) -> dict[str, Any]:
    checked = dict(fields)
    for field, value in fields.items():
        if field in LONGEST:
            checked[field] = _text(field, value)
        elif value is None:
            if field in ("weight", "wait_option"):
                raise DecisionRuleError(f"The {_in_words(field)} can't be empty.")
        elif field == "deadline":
            checked[field] = _deadline(value)
        elif field in CHOICES and value not in CHOICES[field]:
            raise DecisionRuleError(f"The {field} must be one of these: {', '.join(CHOICES[field])}.")
        elif field == "weight" and value not in scoring.WEIGHTS:
            raise DecisionRuleError("The weight must be a whole number from 1 to 5.")
        elif field == "score" and value not in scoring.SCORES:
            raise DecisionRuleError("The score must be a whole number from 1 to 5.")
    return checked


def shown_option_score(score: Fraction | None) -> float | None:
    """With one decimal. Halves go up, as people round by hand."""
    return None if score is None else math.floor(score * 10 + Fraction(1, 2)) / 10


# Reading


def _found(row: dict[str, Any] | None, what: str) -> dict[str, Any]:
    if row is None:
        raise DecisionNotFoundError(f"This {what} doesn't exist.")
    return row


def _in_utc(decision: dict[str, Any]) -> dict[str, Any]:
    return decision | {"created_at": decision["created_at"].astimezone(UTC)}


def _opened(conn: store.Conn, user_id: UUID, decision_id: UUID) -> dict[str, Any]:
    """The whole Decision with its result, as the API answers it."""
    decision = _found(store.get_decision(conn, user_id, decision_id), "Decision")
    options = store.list_options(conn, user_id, decision_id)
    if not decision["wait_option"]:
        options = [option for option in options if not option["is_wait"]]
    criteria = store.list_criteria(conn, user_id, decision_id)
    cells = {
        (cell["option_id"], cell["criterion_id"]): cell
        for cell in store.list_scores(conn, user_id, decision_id)
    }
    analysis = defaultdict(list)
    for item in store.list_analysis_items(conn, user_id, decision_id):
        analysis[item.pop("option_id")].append(item)

    evaluation = scoring.evaluate(
        {criterion["id"]: criterion["weight"] for criterion in criteria},
        {place: cell["score"] for place, cell in cells.items()},
        [option["id"] for option in options],
    )
    places = [(option["id"], criterion["id"]) for option in options for criterion in criteria]
    return _in_utc(decision) | {
        "options": [
            option
            | {
                "option_score": shown_option_score(evaluation.option_scores[option["id"]]),
                "analysis": analysis[option["id"]],
            }
            for option in options
        ],
        "criteria": criteria,
        "scores": [cells[place] for place in places if place in cells],
        "result": {
            "best": evaluation.best,
            "changes": [
                {"criterion_id": change.criterion, "weight": change.weight, "best": change.best}
                for change in evaluation.changes
            ],
        },
    }


def list_decisions(user_id: UUID) -> list[dict[str, Any]]:
    with db.as_user(user_id) as conn:
        return [_in_utc(decision) for decision in store.list_decisions(conn, user_id)]


def get_decision(user_id: UUID, decision_id: UUID) -> dict[str, Any]:
    with db.as_user(user_id) as conn:
        return _opened(conn, user_id, decision_id)


# Changing


@contextmanager
def _changing(user_id: UUID, decision_id: UUID | None = None) -> Iterator[store.Conn]:
    """One transaction that changes this Decision, or adds one. A user's changes run one after the other.

    Otherwise two at once could add up to more Options or Criteria than allowed, which neither of them saw.
    The lock also keeps a Decision from being added to an account that is being deleted.
    """
    with db.as_user(user_id) as conn:
        if account_store.lock_sign_in_account(conn) is None:
            raise account.AccountGoneError
        if decision_id is not None:
            _found(store.get_decision(conn, user_id, decision_id), "Decision")
        yield conn


def add_decision(user_id: UUID, fields: dict[str, Any]) -> dict[str, Any]:
    checked = checked_fields({"title": None, "objective": None} | fields)
    with _changing(user_id) as conn:
        decision_id = store.add(conn, "decisions", user_id, checked | {"wait_option": True})
        _prepare_wait_option(conn, user_id, decision_id)
        return _opened(conn, user_id, decision_id)


def update_decision(user_id: UUID, decision_id: UUID, changes: dict[str, Any]) -> dict[str, Any]:
    checked = checked_fields(changes)
    with _changing(user_id, decision_id) as conn:
        if checked.get("wait_option"):
            _prepare_wait_option(conn, user_id, decision_id)
        if checked:
            store.update(conn, "decisions", user_id, decision_id, checked)
        return _opened(conn, user_id, decision_id)


# Options


def _check_room_for_an_option(others: int) -> None:
    if others >= MOST_OPTIONS:
        raise DecisionRuleError(
            f'A Decision can have {MOST_OPTIONS} Options at most, with "do nothing / wait" while it is on.'
        )


def _prepare_wait_option(conn: store.Conn, user_id: UUID, decision_id: UUID) -> None:
    """Before "do nothing / wait" is switched on: checks that there is room, and adds it the first time."""
    options = store.list_options(conn, user_id, decision_id)
    named = [option for option in options if not option["is_wait"]]
    _check_room_for_an_option(len(named))
    if len(named) == len(options):
        store.add(conn, "options", user_id, {"decision_id": decision_id, "name": WAIT_NAME, "is_wait": True})


def add_option(user_id: UUID, decision_id: UUID, fields: dict[str, Any]) -> dict[str, Any]:
    checked = checked_fields({"name": None} | fields)
    with _changing(user_id, decision_id) as conn:
        _check_room_for_an_option(len(_opened(conn, user_id, decision_id)["options"]))
        store.add(conn, "options", user_id, checked | {"decision_id": decision_id})
        return _opened(conn, user_id, decision_id)


def update_option(
    user_id: UUID, decision_id: UUID, option_id: UUID, changes: dict[str, Any]
) -> dict[str, Any]:
    checked = checked_fields(changes)
    with _changing(user_id, decision_id) as conn:
        _found(store.get_option(conn, user_id, decision_id, option_id), "Option")
        if checked:
            store.update(conn, "options", user_id, option_id, checked)
        return _opened(conn, user_id, decision_id)


def delete_option(user_id: UUID, decision_id: UUID, option_id: UUID) -> dict[str, Any]:
    with _changing(user_id, decision_id) as conn:
        option = _found(store.get_option(conn, user_id, decision_id, option_id), "Option")
        if option["is_wait"]:
            raise DecisionRuleError('"Do nothing / wait" can\'t be deleted. Switch it off instead.')
        store.delete(conn, "options", user_id, option_id)
        return _opened(conn, user_id, decision_id)


# Criteria


def add_criterion(user_id: UUID, decision_id: UUID, fields: dict[str, Any]) -> dict[str, Any]:
    checked = checked_fields({"name": None, "weight": 3} | fields)
    with _changing(user_id, decision_id) as conn:
        if len(store.list_criteria(conn, user_id, decision_id)) >= MOST_CRITERIA:
            raise DecisionRuleError(f"A Decision can have {MOST_CRITERIA} Criteria at most.")
        store.add(conn, "criteria", user_id, checked | {"decision_id": decision_id})
        return _opened(conn, user_id, decision_id)


def update_criterion(
    user_id: UUID, decision_id: UUID, criterion_id: UUID, changes: dict[str, Any]
) -> dict[str, Any]:
    checked = checked_fields(changes)
    with _changing(user_id, decision_id) as conn:
        _found(store.get_criterion(conn, user_id, decision_id, criterion_id), "Criterion")
        if checked:
            store.update(conn, "criteria", user_id, criterion_id, checked)
        return _opened(conn, user_id, decision_id)


def delete_criterion(user_id: UUID, decision_id: UUID, criterion_id: UUID) -> dict[str, Any]:
    with _changing(user_id, decision_id) as conn:
        _found(store.get_criterion(conn, user_id, decision_id, criterion_id), "Criterion")
        store.delete(conn, "criteria", user_id, criterion_id)
        return _opened(conn, user_id, decision_id)


# Scoring Matrix


def set_score(
    user_id: UUID, decision_id: UUID, option_id: UUID, criterion_id: UUID, score: int | None
) -> dict[str, Any]:
    """Fills a cell as the user, or empties it with None."""
    checked_fields({"score": score})
    with _changing(user_id, decision_id) as conn:
        _found(store.get_option(conn, user_id, decision_id, option_id), "Option")
        _found(store.get_criterion(conn, user_id, decision_id, criterion_id), "Criterion")
        if score is None:
            store.delete_score(conn, user_id, option_id, criterion_id)
        else:
            store.set_score(conn, user_id, option_id, criterion_id, score, by="user")
        return _opened(conn, user_id, decision_id)


# Analysis


def _check_levels(item: dict[str, Any]) -> None:
    is_risk = item["section"] == "risk"
    if any((item[field] is not None) != is_risk for field in ("likelihood", "impact")):
        raise DecisionRuleError("A risk needs a likelihood and an impact, and no other item can have them.")


def update_analysis_item(
    user_id: UUID, decision_id: UUID, item_id: UUID, changes: dict[str, Any]
) -> dict[str, Any]:
    checked = checked_fields(changes)
    with _changing(user_id, decision_id) as conn:
        item = _found(store.get_analysis_item(conn, user_id, decision_id, item_id), "analysis item")
        _check_levels(item | checked)
        if checked:
            store.update(conn, "analysis_items", user_id, item_id, checked | {"edited": True})
        return _opened(conn, user_id, decision_id)


def delete_analysis_item(user_id: UUID, decision_id: UUID, item_id: UUID) -> dict[str, Any]:
    with _changing(user_id, decision_id) as conn:
        _found(store.get_analysis_item(conn, user_id, decision_id, item_id), "analysis item")
        store.delete(conn, "analysis_items", user_id, item_id)
        return _opened(conn, user_id, decision_id)
