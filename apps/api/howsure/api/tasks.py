"""Routes for Tasks and their Subtasks."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

from howsure.api.account import Problem, User
from howsure.api.auth import not_signed_in
from howsure.flows import tasks
from howsure.flows.account import AccountGoneError

Status = Literal["todo", "doing", "done", "dropped"]


class TaskInShort(BaseModel):
    id: UUID
    title: str
    status: Status


class Task(BaseModel):
    """`due_date` and `due_time` are in the user's time zone."""

    id: UUID
    created_at: datetime
    parent_id: UUID | None
    title: str
    notes: str | None
    due_date: date | None
    due_time: str | None
    estimate_minutes: int | None
    priority: int | None
    category: str | None
    status: Status
    pinned: bool
    blocked_by: list[TaskInShort]
    blocked: bool
    subtasks: list[TaskInShort]

    @field_validator("due_time", mode="before")
    @classmethod
    def hours_and_minutes(cls, value: time | None) -> str | None:
        return None if value is None else f"{value:%H:%M}"


class TaskChanges(BaseModel):
    """Send only the fields to change. `blocked_by` is the full list of ids."""

    title: str | None = None
    notes: str | None = None
    due_date: str | None = None
    due_time: str | None = None
    estimate_minutes: int | None = None
    priority: int | None = None
    category: str | None = None
    status: Status | None = None
    pinned: bool | None = None
    blocked_by: list[UUID] | None = None


class NewTask(TaskChanges):
    """Only `title` is needed. `parent_id` makes it a Subtask."""

    parent_id: UUID | None = None


router = APIRouter(tags=["tasks"], responses={status: {"model": Problem} for status in (401, 422, 503)})


@contextmanager
def _refusals_as_answers() -> Iterator[None]:
    try:
        yield
    except tasks.TaskRuleError as error:
        raise HTTPException(422, str(error)) from error
    except tasks.TaskNotFoundError as error:
        raise HTTPException(404, "This Task doesn't exist.") from error
    except AccountGoneError as error:
        raise not_signed_in() from error


@router.get("/tasks", operation_id="list_tasks")
def list_tasks(user: User, show: Literal["open", "done", "dropped"] = "open") -> list[Task]:
    """`open` is in ranking order, the others start with the last one finished."""
    with _refusals_as_answers():
        return [Task(**task) for task in tasks.list_tasks(user.user_id, show)]


@router.post("/tasks", operation_id="add_task", status_code=201)
def add_task(new: NewTask, user: User) -> Task:
    with _refusals_as_answers():
        return Task(**tasks.add_task(user.user_id, new.model_dump(exclude_unset=True)))


@router.get("/tasks/{task_id}", operation_id="get_task", responses={404: {"model": Problem}})
def get_task(task_id: UUID, user: User) -> Task:
    with _refusals_as_answers():
        return Task(**tasks.get_task(user.user_id, task_id))


@router.patch("/tasks/{task_id}", operation_id="update_task", responses={404: {"model": Problem}})
def update_task(task_id: UUID, changes: TaskChanges, user: User) -> Task:
    with _refusals_as_answers():
        return Task(**tasks.update_task(user.user_id, task_id, changes.model_dump(exclude_unset=True)))


@router.delete(
    "/tasks/{task_id}", operation_id="delete_task", status_code=204, responses={404: {"model": Problem}}
)
def delete_task(task_id: UUID, user: User) -> None:
    """Also deletes its Subtasks and its blocking links."""
    with _refusals_as_answers():
        tasks.delete_task(user.user_id, task_id)
