"""The ranking rule of docs/ARCHITECTURE.md."""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class RankedTask:
    """Due values are in the user's time zone."""

    id: UUID
    blocked: bool
    pinned: bool
    due_date: date | None
    due_time: time | None
    estimate_minutes: int | None
    priority: int | None
    created_at: datetime


def rank(tasks: Iterable[RankedTask], *, now: datetime, free_minutes: int) -> list[RankedTask]:
    """`now` is aware and in the user's time zone."""
    return sorted(tasks, key=lambda task: _place(task, now, free_minutes))


def free_minutes_left(now: datetime, work_start: time, work_end: time) -> int:
    """Whole minutes from now to the end of today's working hours, 0 outside them."""
    if not work_start <= now.time() < work_end:
        return 0
    end = datetime.combine(now.date(), work_end, now.tzinfo)
    # In UTC, because a clock change makes the day longer or shorter than the clock says.
    return max(0, (end.astimezone(UTC) - now.astimezone(UTC)) // timedelta(minutes=1))


def _place(task: RankedTask, now: datetime, free_minutes: int) -> tuple[Any, ...]:
    """One value per line of the ranking rule, lowest first, and then the id."""
    estimate = task.estimate_minutes
    return (
        task.blocked,
        not task.pinned,
        _urgency(task, now),
        math.inf if task.priority is None else task.priority,
        _due_window(task.due_date, now.date()),
        estimate is None or estimate > free_minutes,
        math.inf if estimate is None else estimate,
        task.created_at,
        task.id,
    )


def _urgency(task: RankedTask, now: datetime) -> int:
    """0 overdue, 1 due today, 2 everything else."""
    today = now.date()
    if task.due_date is None or task.due_date > today:
        return 2
    time_has_passed = task.due_time is not None and task.due_time < now.time()
    return 0 if task.due_date < today or time_has_passed else 1


def _due_window(due_date: date | None, today: date) -> int:
    """0 due in the next 7 days, 1 later, 2 no due date. Overdue and today never meet the others here."""
    if due_date is None:
        return 2
    return 0 if due_date <= today + timedelta(days=7) else 1
