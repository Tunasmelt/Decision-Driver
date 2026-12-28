"""The ranking rule of docs/ARCHITECTURE.md. Stub: the agreed names only."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time
from uuid import UUID


@dataclass(frozen=True)
class RankedTask:
    id: UUID
    blocked: bool
    pinned: bool
    due_date: date | None
    due_time: time | None
    estimate_minutes: int | None
    priority: int | None
    created_at: datetime


def rank(tasks: Iterable[RankedTask], *, now: datetime, free_minutes: int) -> list[RankedTask]:
    raise NotImplementedError("the ranking rule is not implemented")
