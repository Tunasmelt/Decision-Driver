"""Use cases for Tasks, their Subtasks and which Task blocks which."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import MAXYEAR, MINYEAR, UTC, date, datetime, time
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from howsure.domain import ranking
from howsure.flows import account
from howsure.store import account as account_store
from howsure.store import db
from howsure.store import tasks as store

CLOCK_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
CALENDAR_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
OPEN = ("todo", "doing")
SHOWN = {"open": OPEN, "done": ("done",), "dropped": ("dropped",)}
MOST_MINUTES = 2**31 - 1  # The most that the database column holds.


class TaskRuleError(Exception):
    """The request breaks a rule. The message is a sentence for the user."""


class TaskNotFoundError(Exception):
    """The user has no Task with this id."""


# Fields


def _text(field: str, value: str) -> str:
    if "\x00" in value:
        raise TaskRuleError(f"The {field} holds a character that can't be saved.")
    return value


def _due_date(value: str) -> date:
    try:
        due = date.fromisoformat(value) if CALENDAR_DATE.fullmatch(value) else None
    except ValueError:
        due = None
    # The first and last year have moments that fall outside the calendar in another time zone.
    if due is None or not MINYEAR < due.year < MAXYEAR:
        raise TaskRuleError("The due date must be a date such as 2026-12-30.")
    return due


def _due_time(value: str) -> time:
    if not CLOCK_TIME.fullmatch(value):
        raise TaskRuleError("The due time must be a time such as 15:00.")
    return time.fromisoformat(value)


def checked_fields(fields: dict[str, Any]) -> dict[str, Any]:
    checked = dict(fields)
    for field, value in fields.items():
        if field == "title":
            checked[field] = _text(field, value or "").strip()
            if not checked[field]:
                raise TaskRuleError("Enter a title for the Task.")
        elif field == "blocked_by":
            checked[field] = list(dict.fromkeys(value or []))
        elif value is None:
            if field in ("status", "pinned"):
                raise TaskRuleError(f"The field {field} can't be empty.")
        elif field == "notes":
            checked[field] = _text(field, value) if value.strip() else None
        elif field == "category":
            checked[field] = _text(field, value).strip() or None
        elif field == "due_date":
            checked[field] = _due_date(value)
        elif field == "due_time":
            checked[field] = _due_time(value)
        elif field == "estimate_minutes" and not 0 < value <= MOST_MINUTES:
            raise TaskRuleError("The estimate must be a whole number of minutes above 0.")
        elif field == "priority" and not 1 <= value <= 4:
            raise TaskRuleError("The Priority must be 1, 2, 3 or 4.")
    return checked


def due_columns(due_date: date | None, due_time: time | None, zone: ZoneInfo) -> dict[str, Any]:
    """How a due date and time in the user's time zone are stored."""
    if due_time is None:
        return {"due_date": due_date, "due_at": None}
    if due_date is None:
        raise TaskRuleError("A due time needs a due date.")
    return {"due_date": None, "due_at": datetime.combine(due_date, due_time, zone).astimezone(UTC)}


def due_in_zone(row: dict[str, Any], zone: ZoneInfo) -> tuple[date | None, time | None]:
    if row["due_at"] is None:
        return row["due_date"], None
    due = row["due_at"].astimezone(zone)
    return due.date(), due.time()


def _columns(checked: dict[str, Any], before: dict[str, Any] | None, zone: ZoneInfo) -> dict[str, Any]:
    """The columns to save. `before` is the Task as it is now, or None for a new one."""
    columns = {k: v for k, v in checked.items() if k not in ("due_date", "due_time", "blocked_by")}
    if "due_date" in checked or "due_time" in checked:
        old_date, old_time = due_in_zone(before, zone) if before else (None, None)
        columns |= due_columns(checked.get("due_date", old_date), checked.get("due_time", old_time), zone)
    if "status" in checked and (before is None or checked["status"] != before["status"]):
        columns["finished_at"] = None if checked["status"] in OPEN else datetime.now(UTC)
    return columns


# Reading


def _zone(profile: dict[str, Any]) -> ZoneInfo:
    return ZoneInfo(profile["time_zone"] or "UTC")


def _with_links(
    conn: store.Conn, user_id: UUID, rows: list[dict[str, Any]], zone: ZoneInfo
) -> list[dict[str, Any]]:
    """The Tasks as the API answers them. Takes two queries, however many Tasks there are."""
    ids = [row["id"] for row in rows]
    subtasks = store.list_subtasks(conn, user_id, ids)
    blockers = store.list_blockers(conn, user_id, ids)
    tasks = []
    for row in rows:
        due_date, due_time = due_in_zone(row, zone)
        blocked_by = blockers.get(row["id"], [])
        task = {field: value for field, value in row.items() if field != "due_at"} | {
            "created_at": row["created_at"].astimezone(UTC),
            "due_date": due_date,
            "due_time": due_time,
            "blocked_by": blocked_by,
            "blocked": any(blocker["status"] in OPEN for blocker in blocked_by),
            "subtasks": subtasks.get(row["id"], []),
        }
        tasks.append(task)
    return tasks


def _ranked(tasks: list[dict[str, Any]], profile: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    by_id = {task["id"]: task for task in tasks}
    fields = ranking.RankedTask.__dataclass_fields__
    ranked = ranking.rank(
        (ranking.RankedTask(**{field: task[field] for field in fields}) for task in tasks),
        now=now,
        free_minutes=ranking.free_minutes_left(now, profile["work_start"], profile["work_end"]),
    )
    return [by_id[task.id] for task in ranked]


def list_tasks(user_id: UUID, show: str) -> list[dict[str, Any]]:
    profile = account.get_profile(user_id)
    zone = _zone(profile)
    with db.as_user(user_id) as conn:
        tasks = _with_links(conn, user_id, store.list_tasks(conn, user_id, list(SHOWN[show])), zone)
    return _ranked(tasks, profile, datetime.now(zone)) if show == "open" else tasks


def _opened(conn: store.Conn, user_id: UUID, task_id: UUID, zone: ZoneInfo) -> dict[str, Any]:
    row = store.get_task(conn, user_id, task_id)
    if row is None:
        raise TaskNotFoundError
    return _with_links(conn, user_id, [row], zone)[0]


def get_task(user_id: UUID, task_id: UUID) -> dict[str, Any]:
    zone = _zone(account.get_profile(user_id))
    with db.as_user(user_id) as conn:
        return _opened(conn, user_id, task_id, zone)


# Changing


@contextmanager
def _changing(user_id: UUID) -> Iterator[store.Conn]:
    """One transaction that changes Tasks. A user's changes run one after the other.

    Otherwise two at once could add up to a cycle, or to a Subtask of a Subtask, that neither of them saw.
    The lock also keeps a Task from being added to an account that is being deleted.
    """
    with db.as_user(user_id) as conn:
        if account_store.lock_sign_in_account(conn) is None:
            raise account.AccountGoneError
        yield conn


def _check_parent(conn: store.Conn, user_id: UUID, parent_id: UUID) -> None:
    parent = store.get_task(conn, user_id, parent_id)
    if parent is None:
        raise TaskRuleError("The Task to add this Subtask to doesn't exist.")
    if parent["parent_id"] is not None:
        raise TaskRuleError("A Subtask can't have Subtasks of its own.")


def _save_blockers(conn: store.Conn, user_id: UUID, task_id: UUID, blocker_ids: list[UUID]) -> None:
    if store.count_tasks(conn, user_id, blocker_ids) != len(blocker_ids):
        raise TaskRuleError("A Task in the blocked-by list doesn't exist.")
    if store.is_blocked_through(conn, user_id, blocker_ids, task_id):
        raise TaskRuleError("A Task can't be blocked by itself, directly or through other Tasks.")
    store.set_blockers(conn, user_id, task_id, blocker_ids)


def add_task(user_id: UUID, fields: dict[str, Any]) -> dict[str, Any]:
    checked = checked_fields({"title": None} | fields)
    zone = _zone(account.get_profile(user_id))
    columns = _columns(checked, None, zone)
    with _changing(user_id) as conn:
        if columns.get("parent_id") is not None:
            _check_parent(conn, user_id, columns["parent_id"])
        task_id = store.add_task(conn, user_id, columns)
        _save_blockers(conn, user_id, task_id, checked.get("blocked_by", []))
        return _opened(conn, user_id, task_id, zone)


def update_task(user_id: UUID, task_id: UUID, changes: dict[str, Any]) -> dict[str, Any]:
    checked = checked_fields(changes)
    zone = _zone(account.get_profile(user_id))
    with _changing(user_id) as conn:
        before = store.get_task(conn, user_id, task_id)
        if before is None:
            raise TaskNotFoundError
        if columns := _columns(checked, before, zone):
            store.update_task(conn, user_id, task_id, columns)
        if "blocked_by" in checked:
            _save_blockers(conn, user_id, task_id, checked["blocked_by"])
        return _opened(conn, user_id, task_id, zone)


def delete_task(user_id: UUID, task_id: UUID) -> None:
    with _changing(user_id) as conn:
        if not store.delete_task(conn, user_id, task_id):
            raise TaskNotFoundError
