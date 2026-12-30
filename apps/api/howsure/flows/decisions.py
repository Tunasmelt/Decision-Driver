"""Use cases for Decisions: their Options, Criteria, Scoring Matrix, result and analysis."""

import logging
import math
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from fractions import Fraction
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from howsure.ai import adapter, usage
from howsure.domain import scoring
from howsure.flows import account
from howsure.flows.tasks import CALENDAR_DATE
from howsure.store import account as account_store
from howsure.store import db
from howsure.store import decisions as store

logger = logging.getLogger(__name__)

FEWEST_OPTIONS = 2
MOST_OPTIONS = 6
MOST_CRITERIA = 20
AI_TRIES = 2
AI_UNAVAILABLE = "AI is not available right now. Try again later, or go on without it."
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


class AiLimitError(Exception):
    """The user has used up their AI calls. The message is a sentence for the user."""

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = retry_after  # Seconds.


class AiAnswerError(Exception):
    """The AI gave no valid answer, also when asked again. The message is a sentence for the user."""


class AiUnavailableError(Exception):
    """The AI service gave no answer, or isn't set up. The message is a sentence for the user."""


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


def _check_room_for_a_criterion(others: int) -> None:
    if others >= MOST_CRITERIA:
        raise DecisionRuleError(f"A Decision can have {MOST_CRITERIA} Criteria at most.")


def add_criterion(user_id: UUID, decision_id: UUID, fields: dict[str, Any]) -> dict[str, Any]:
    checked = checked_fields({"name": None, "weight": 3} | fields)
    with _changing(user_id, decision_id) as conn:
        _check_room_for_a_criterion(len(store.list_criteria(conn, user_id, decision_id)))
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


# AI. Nothing here keeps a transaction open while the AI service is at work, because that can take a while.


def _reserve_ai_call(user_id: UUID, call: adapter.Call) -> UUID:
    """Counts the call before it is made, with the highest cost it can have.

    A user's calls are counted one after the other, so that two at once can't both be the last one allowed.
    """
    with _changing(user_id) as conn:
        now = datetime.now(UTC)
        profile = account_store.get_profile(conn, user_id)
        zone = ZoneInfo(profile["time_zone"] if profile and profile["time_zone"] else "UTC")
        used = store.ai_used_since(
            conn,
            user_id,
            usage.today(now, zone).start,
            usage.this_month(now, zone).start,
            now - usage.LONGEST_RUN,
        )
        if refusal := usage.refusal(*used, now, zone):
            raise AiLimitError(refusal.message, refusal.retry_after)
        values = {"feature": call.feature, "model": call.model, "cost_usd": call.highest_cost}
        return store.add(conn, "ai_calls", user_id, values | {"created_at": now})


def _finish_ai_call(user_id: UUID, call_id: UUID, started: float, values: dict[str, Any]) -> None:
    duration_ms = round((time.monotonic() - started) * 1000)
    with db.as_user(user_id) as conn:
        store.update(conn, "ai_calls", user_id, call_id, values | {"duration_ms": duration_ms})


def _ask_ai[T](user_id: UUID, feature: str, data: dict[str, Any], read: Callable[[str | None], T]) -> T:
    """The answer as `read` returns it. An invalid one is retried once, and every try counts as a call."""
    # Only the kind of an error is logged: more of it could show the user's texts.
    try:
        call = adapter.prepare(feature, data)
    except adapter.UnavailableError as error:
        logger.warning("AI is not set up for %s: %s", feature, error)
        raise AiUnavailableError(AI_UNAVAILABLE) from error
    for _ in range(AI_TRIES):
        call_id = _reserve_ai_call(user_id, call)
        started = time.monotonic()
        try:
            reply = adapter.send(call)
        except adapter.UnavailableError as error:
            _finish_ai_call(user_id, call_id, started, {"cost_usd": error.cost})
            logger.warning("AI call %s for %s failed: %s", call_id, feature, error)
            raise AiUnavailableError(AI_UNAVAILABLE) from error
        tokens = {"input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens}
        _finish_ai_call(user_id, call_id, started, tokens | {"cost_usd": reply.cost})
        try:
            return read(reply.text)
        except adapter.InvalidAnswerError as error:
            logger.warning("AI call %s for %s gave an invalid answer: %s", call_id, feature, error)
    raise AiAnswerError("The AI's answer could not be used, so nothing was saved. Try again.")


def suggest_criteria(user_id: UUID, decision_id: UUID) -> list[dict[str, Any]]:
    """Saves none of them."""
    decision = get_decision(user_id, decision_id)
    names = [criterion["name"] for criterion in decision["criteria"]]
    _check_room_for_a_criterion(len(names))
    data = {field: decision[field] for field in ("title", "objective", "category")} | {"criteria": names}
    suggestions = _ask_ai(
        user_id, "criteria-suggestion", data, lambda text: adapter.read_suggestions(text, names)
    )
    return [suggestion.model_dump() for suggestion in suggestions]


def _analysis_data(
    decision: dict[str, Any], options: dict[str, dict[str, Any]], criteria: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    about = ("title", "objective", "category", "importance", "reversibility")
    about_option = ("name", "description", "rough_cost", "rough_time")
    return {field: decision[field] for field in about} | {
        "deadline": decision["deadline"] and decision["deadline"].isoformat(),
        "options": [
            {"option": key} | {field: option[field] for field in about_option}
            for key, option in options.items()
        ],
        "criteria": [
            {"criterion": key, "name": criterion["name"], "weight": criterion["weight"]}
            for key, criterion in criteria.items()
        ],
    }


def _analysis_items(analysis: adapter.OptionAnalysis) -> list[dict[str, Any]]:
    texts = [
        *(("pro", text) for text in analysis.pros),
        *(("con", text) for text in analysis.cons),
        *(("risk", risk) for risk in analysis.risks),
        ("short_term", analysis.short_term),
        ("long_term", analysis.long_term),
        ("cost_benefit", analysis.cost_benefit),
        *(("question", text) for text in analysis.questions),
    ]
    return [
        {"section": section} | ({"text": item} if isinstance(item, str) else item.model_dump())
        for section, item in texts
    ]


def analyse(user_id: UUID, decision_id: UUID) -> dict[str, Any]:
    """Replaces what AI wrote about these Options. What the user edited or filled in stays."""
    decision = get_decision(user_id, decision_id)
    if len(decision["options"]) < FEWEST_OPTIONS:
        raise DecisionRuleError(
            f"An analysis needs at least {FEWEST_OPTIONS} Options."
            ' "Do nothing / wait" counts as one while it is on.'
        )
    options = {f"option_{n}": option for n, option in enumerate(decision["options"], 1)}
    criteria = {f"criterion_{n}": criterion for n, criterion in enumerate(decision["criteria"], 1)}
    analysed = _ask_ai(
        user_id,
        "decision-analysis",
        _analysis_data(decision, options, criteria),
        lambda text: adapter.read_analysis(text, list(options), list(criteria)),
    )
    with _changing(user_id, decision_id) as conn:
        # The user may have changed the Decision while the AI was at work.
        option_ids = {option["id"] for option in store.list_options(conn, user_id, decision_id)}
        criterion_ids = {criterion["id"] for criterion in store.list_criteria(conn, user_id, decision_id)}
        filled_by_user = {
            (cell["option_id"], cell["criterion_id"])
            for cell in store.list_scores(conn, user_id, decision_id)
            if cell["by"] == "user"
        }
        for analysis in analysed:
            option_id = options[analysis.option]["id"]
            if option_id not in option_ids:
                continue
            store.delete_unedited_analysis_items(conn, user_id, option_id)
            store.add_analysis_items(conn, user_id, option_id, _analysis_items(analysis))
            for proposed in analysis.scores:
                criterion_id = criteria[proposed.criterion]["id"]
                if criterion_id in criterion_ids and (option_id, criterion_id) not in filled_by_user:
                    store.set_score(
                        conn,
                        user_id,
                        option_id,
                        criterion_id,
                        proposed.score,
                        by="ai",
                        reason=proposed.reason,
                    )
        return _opened(conn, user_id, decision_id)
