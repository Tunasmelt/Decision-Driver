"""Queries for Tasks, their Subtasks and which Task blocks which.

Each takes the connection of a howsure.store.db transaction, so that a flow decides what happens together.
"""

from collections import defaultdict
from typing import Any
from uuid import UUID

from psycopg import Connection, sql
from psycopg.rows import DictRow

Conn = Connection[DictRow]
InShort = dict[UUID, list[dict[str, Any]]]

SELECT = (
    "select id, created_at, parent_id, title, notes, due_date, due_at, estimate_minutes, priority, category,"
    " status, pinned from tasks where user_id = %s"
)


def get_task(conn: Conn, user_id: UUID, task_id: UUID) -> dict[str, Any] | None:
    return conn.execute(SELECT + " and id = %s", [user_id, task_id]).fetchone()


def list_tasks(conn: Conn, user_id: UUID, statuses: list[str]) -> list[dict[str, Any]]:
    """Tasks that are not Subtasks, the last one finished first."""
    query = SELECT + " and parent_id is null and status = any(%s) order by finished_at desc nulls last, id"
    return conn.execute(query, [user_id, statuses]).fetchall()


def _grouped(rows: list[dict[str, Any]]) -> InShort:
    """The rows under the Task they belong to, which each row names in `of_task`."""
    groups: InShort = defaultdict(list)
    for row in rows:
        groups[row.pop("of_task")].append(row)
    return groups


def list_subtasks(conn: Conn, user_id: UUID, task_ids: list[UUID]) -> InShort:
    """The Subtasks of all these Tasks, oldest first."""
    query = (
        "select parent_id as of_task, id, title, status from tasks"
        " where user_id = %s and parent_id = any(%s) order by created_at, id"
    )
    return _grouped(conn.execute(query, [user_id, task_ids]).fetchall())


def list_blockers(conn: Conn, user_id: UUID, task_ids: list[UUID]) -> InShort:
    """The Tasks that block each of these Tasks, oldest first."""
    query = (
        "select b.task_id as of_task, t.id, t.title, t.status from task_blockers b"
        " join tasks t on t.user_id = b.user_id and t.id = b.blocker_id"
        " where b.user_id = %s and b.task_id = any(%s) order by t.created_at, t.id"
    )
    return _grouped(conn.execute(query, [user_id, task_ids]).fetchall())


def count_tasks(conn: Conn, user_id: UUID, task_ids: list[UUID]) -> int:
    """How many of these ids are Tasks of the user."""
    query = "select count(*) as found from tasks where user_id = %s and id = any(%s)"
    return conn.execute(query, [user_id, task_ids]).fetchone()["found"]


def add_task(conn: Conn, user_id: UUID, values: dict[str, Any]) -> UUID:
    query = sql.SQL("insert into tasks (user_id, {}) values (%s, {}) returning id").format(
        sql.SQL(", ").join(map(sql.Identifier, values)), sql.SQL(", ").join(sql.Placeholder() * len(values))
    )
    return conn.execute(query, [user_id, *values.values()]).fetchone()["id"]


def update_task(conn: Conn, user_id: UUID, task_id: UUID, values: dict[str, Any]) -> None:
    assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(field)) for field in values)
    conn.execute(
        sql.SQL("update tasks set {} where user_id = %s and id = %s").format(assignments),
        [*values.values(), user_id, task_id],
    )


def delete_task(conn: Conn, user_id: UUID, task_id: UUID) -> bool:
    """Also deletes its Subtasks and every blocking link. False if there is no such Task."""
    return conn.execute("delete from tasks where user_id = %s and id = %s", [user_id, task_id]).rowcount > 0


def is_blocked_through(conn: Conn, user_id: UUID, task_ids: list[UUID], wanted: UUID) -> bool:
    """Whether `wanted` is one of these Tasks, or blocks one of them directly or through others."""
    query = (
        "with recursive found (id) as ("
        " select unnest(%s::uuid[])"
        " union"
        " select b.blocker_id from task_blockers b join found on b.task_id = found.id where b.user_id = %s"
        ") select exists (select from found where id = %s) as blocked"
    )
    return conn.execute(query, [task_ids, user_id, wanted]).fetchone()["blocked"]


def set_blockers(conn: Conn, user_id: UUID, task_id: UUID, blocker_ids: list[UUID]) -> None:
    conn.execute(
        "delete from task_blockers where user_id = %s and task_id = %s and blocker_id <> all(%s)",
        [user_id, task_id, blocker_ids],
    )
    conn.execute(
        "insert into task_blockers (user_id, task_id, blocker_id) select %s, %s, unnest(%s::uuid[])"
        " on conflict do nothing",
        [user_id, task_id, blocker_ids],
    )
