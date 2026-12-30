"""Queries for Decisions, their Options, Criteria, scores and analysis items, and for the AI calls.

Each takes the connection of a howsure.store.db transaction, so that a flow decides what happens together.
"""

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from psycopg import Connection, sql
from psycopg.rows import DictRow

Conn = Connection[DictRow]
Table = Literal["decisions", "options", "criteria", "analysis_items", "ai_calls"]

DECISIONS = (
    "select id, created_at, coalesce(title, objective) as title, objective, deadline, category, importance,"
    " reversibility, status, wait_option from decisions where user_id = %s"
)
OPTIONS = (
    "select id, name, description, rough_cost, rough_time, is_wait from options"
    " where user_id = %s and decision_id = %s"
)
CRITERIA = "select id, name, weight from criteria where user_id = %s and decision_id = %s"
ANALYSIS_ITEMS = (
    "select i.id, i.option_id, i.section, i.text, i.likelihood, i.impact, i.edited from analysis_items i"
    " join options o on o.user_id = i.user_id and o.id = i.option_id"
    " where i.user_id = %s and o.decision_id = %s"
)


# Reading


def list_decisions(conn: Conn, user_id: UUID) -> list[dict[str, Any]]:
    """Newest first."""
    return conn.execute(DECISIONS + " order by created_at desc, id", [user_id]).fetchall()


def get_decision(conn: Conn, user_id: UUID, decision_id: UUID) -> dict[str, Any] | None:
    return conn.execute(DECISIONS + " and id = %s", [user_id, decision_id]).fetchone()


def list_options(conn: Conn, user_id: UUID, decision_id: UUID) -> list[dict[str, Any]]:
    """Oldest first, and then "do nothing / wait", also while it is off."""
    return conn.execute(OPTIONS + " order by is_wait, created_at, id", [user_id, decision_id]).fetchall()


def get_option(conn: Conn, user_id: UUID, decision_id: UUID, option_id: UUID) -> dict[str, Any] | None:
    return conn.execute(OPTIONS + " and id = %s", [user_id, decision_id, option_id]).fetchone()


def list_criteria(conn: Conn, user_id: UUID, decision_id: UUID) -> list[dict[str, Any]]:
    """Oldest first."""
    return conn.execute(CRITERIA + " order by created_at, id", [user_id, decision_id]).fetchall()


def get_criterion(conn: Conn, user_id: UUID, decision_id: UUID, criterion_id: UUID) -> dict[str, Any] | None:
    return conn.execute(CRITERIA + " and id = %s", [user_id, decision_id, criterion_id]).fetchone()


def list_scores(conn: Conn, user_id: UUID, decision_id: UUID) -> list[dict[str, Any]]:
    query = (
        "select s.option_id, s.criterion_id, s.score, s.reason, s.by from scores s"
        " join options o on o.user_id = s.user_id and o.id = s.option_id"
        " where s.user_id = %s and o.decision_id = %s"
    )
    return conn.execute(query, [user_id, decision_id]).fetchall()


def list_analysis_items(conn: Conn, user_id: UUID, decision_id: UUID) -> list[dict[str, Any]]:
    """The items of all its Options, in the order they were saved."""
    query = ANALYSIS_ITEMS + " order by i.created_at, i.position, i.id"
    return conn.execute(query, [user_id, decision_id]).fetchall()


def get_analysis_item(conn: Conn, user_id: UUID, decision_id: UUID, item_id: UUID) -> dict[str, Any] | None:
    return conn.execute(ANALYSIS_ITEMS + " and i.id = %s", [user_id, decision_id, item_id]).fetchone()


# Changing


def add(conn: Conn, table: Table, user_id: UUID, values: dict[str, Any]) -> UUID:
    query = sql.SQL("insert into {} (user_id, {}) values (%s, {}) returning id").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, values)),
        sql.SQL(", ").join(sql.Placeholder() * len(values)),
    )
    return conn.execute(query, [user_id, *values.values()]).fetchone()["id"]


def update(conn: Conn, table: Table, user_id: UUID, row_id: UUID, values: dict[str, Any]) -> None:
    assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(field)) for field in values)
    conn.execute(
        sql.SQL("update {} set {} where user_id = %s and id = %s").format(sql.Identifier(table), assignments),
        [*values.values(), user_id, row_id],
    )


def delete(conn: Conn, table: Table, user_id: UUID, row_id: UUID) -> None:
    """Also deletes the scores and analysis items that belong to it."""
    query = sql.SQL("delete from {} where user_id = %s and id = %s").format(sql.Identifier(table))
    conn.execute(query, [user_id, row_id])


def set_score(
    conn: Conn,
    user_id: UUID,
    option_id: UUID,
    criterion_id: UUID,
    score: int,
    *,
    by: Literal["user", "ai"],
    reason: str | None = None,
) -> None:
    """Fills the cell, whoever filled it before."""
    conn.execute(
        "insert into scores (user_id, option_id, criterion_id, score, by, reason)"
        " values (%s, %s, %s, %s, %s, %s)"
        " on conflict (user_id, option_id, criterion_id)"
        " do update set score = excluded.score, by = excluded.by, reason = excluded.reason",
        [user_id, option_id, criterion_id, score, by, reason],
    )


def delete_score(conn: Conn, user_id: UUID, option_id: UUID, criterion_id: UUID) -> None:
    conn.execute(
        "delete from scores where user_id = %s and option_id = %s and criterion_id = %s",
        [user_id, option_id, criterion_id],
    )


def add_analysis_items(conn: Conn, user_id: UUID, option_id: UUID, items: Iterable[dict[str, Any]]) -> None:
    """Each item has `section` and `text`, and a risk also has `likelihood` and `impact`."""
    for position, item in enumerate(items):
        add(conn, "analysis_items", user_id, item | {"option_id": option_id, "position": position})


def delete_unedited_analysis_items(conn: Conn, user_id: UUID, option_id: UUID) -> None:
    """Deletes what AI wrote about the Option and the user left as it was."""
    conn.execute(
        "delete from analysis_items where user_id = %s and option_id = %s and not edited",
        [user_id, option_id],
    )


# AI calls


def ai_used_since(
    conn: Conn, user_id: UUID, day: datetime, month: datetime, running: datetime
) -> tuple[int, Decimal, Decimal]:
    """The number of calls since `day`, and the dollars since `month`, which started no later.

    The last are those of the dollars that belong to calls since `running` that have not ended.
    """
    used = conn.execute(
        "select count(*) filter (where created_at >= %s) as calls, coalesce(sum(cost_usd), 0) as dollars,"
        " coalesce(sum(cost_usd) filter (where duration_ms is null and created_at >= %s), 0) as running"
        " from ai_calls where user_id = %s and created_at >= %s",
        [day, running, user_id, month],
    ).fetchone()
    return used["calls"], used["dollars"], used["running"]
