"""Queries for profiles, Sign-in Sessions, exports, deletion and the audit log.

Each takes the connection of a howsure.store.db transaction, so that a flow decides what happens together.
"""

import base64
import hashlib
import hmac
from datetime import UTC, datetime
from typing import Any, NamedTuple
from uuid import UUID

from psycopg import Connection, sql
from psycopg.rows import DictRow

from howsure.config import required

NOT_EXPORTED = {"google_connections"}

Conn = Connection[DictRow]


class Rows(NamedTuple):
    columns: list[str]
    rows: list[dict[str, Any]]


def _in_utc(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v.astimezone(UTC) if isinstance(v, datetime) else v for k, v in row.items()}


# Sign-in, through the security definer functions of the first migration


def is_active_sign_in_session(conn: Conn, session_id: UUID) -> bool:
    return conn.execute("select is_active_sign_in_session(%s) as active", [session_id]).fetchone()["active"]


def list_sign_in_sessions(conn: Conn) -> list[dict[str, Any]]:
    return [_in_utc(row) for row in conn.execute("select * from list_sign_in_sessions()")]


def delete_sign_in_sessions(conn: Conn) -> None:
    conn.execute("select delete_sign_in_sessions()")


def lock_sign_in_account(conn: Conn) -> dict[str, Any] | None:
    """The user's name and email. Until the transaction ends, no other one can delete the account."""
    return conn.execute("select * from lock_sign_in_account()").fetchone()


# Audit log


def _keyed_hash(value: str) -> bytes:
    key = base64.b64decode(required("AUDIT_HASH_KEY"), validate=True)
    return hmac.digest(key, value.encode(), hashlib.sha256)


def record_event(conn: Conn, event: str, user_id: UUID) -> None:
    conn.execute(
        "insert into audit_log (event, user_ref) values (%s, %s)", [event, _keyed_hash(str(user_id)).hex()]
    )


def record_sign_in(conn: Conn, user_id: UUID, session_id: UUID) -> None:
    # The row's id follows from the Sign-in Session, so a second row for the same one is a conflict.
    row_id = UUID(bytes=_keyed_hash(f"sign_in:{session_id}")[:16])
    conn.execute(
        "insert into audit_log (id, event, user_ref) values (%s, 'sign_in', %s) on conflict do nothing",
        [row_id, _keyed_hash(str(user_id)).hex()],
    )


# Profile


def get_profile(conn: Conn, user_id: UUID, *, lock: bool = False) -> dict[str, Any] | None:
    """With `lock`, nobody else can change the profile until the transaction ends."""
    query = (
        "select name, time_zone, language, week_start_day, work_start, work_end"
        " from profiles where user_id = %s"
    )
    return conn.execute(query + (" for update" if lock else ""), [user_id]).fetchone()


def add_profile(conn: Conn, user_id: UUID, name: str) -> None:
    conn.execute(
        "insert into profiles (user_id, name) values (%s, %s) on conflict do nothing", [user_id, name]
    )


def update_profile(conn: Conn, user_id: UUID, changes: dict[str, Any]) -> None:
    assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(field)) for field in changes)
    conn.execute(
        sql.SQL("update profiles set {} where user_id = %s").format(assignments), [*changes.values(), user_id]
    )


# Export and deletion


def _user_tables(conn: Conn) -> list[str]:
    """Every table with a user_id, so that a new one is exported and deleted without a change here."""
    found = conn.execute(
        "select c.relname as name from pg_class c"
        " join pg_attribute a on a.attrelid = c.oid and a.attname = 'user_id' and not a.attisdropped"
        " where c.relnamespace = 'public'::regnamespace and c.relkind in ('r', 'p') and not c.relispartition"
        " order by c.relname"
    )
    return [row["name"] for row in found]


def export_rows(conn: Conn, user_id: UUID) -> dict[str, Rows]:
    tables = {}
    for table in _user_tables(conn):
        if table in NOT_EXPORTED:
            continue
        query = sql.SQL("select * from {} where user_id = %s order by created_at").format(
            sql.Identifier(table)
        )
        cursor = conn.execute(query, [user_id])
        columns = [column.name for column in cursor.description]
        tables[table] = Rows(columns, [_in_utc(row) for row in cursor])
    return tables


def delete_user(conn: Conn, user_id: UUID) -> list[UUID]:
    """Deletes every row of the user. Returns the ids of the Google tokens now queued for revocation."""
    queued = conn.execute(
        "with gone as (delete from google_connections where user_id = %s returning refresh_token_encrypted)"
        " insert into google_revocations (refresh_token_encrypted)"
        " select refresh_token_encrypted from gone returning id",
        [user_id],
    ).fetchall()
    # Sign-in goes first: a request that is adding a profile holds a lock there, and its row must be deleted too.
    conn.execute("select delete_sign_in_account()")
    for table in _user_tables(conn):
        conn.execute(sql.SQL("delete from {} where user_id = %s").format(sql.Identifier(table)), [user_id])
    return [row["id"] for row in queued]


# Google tokens still to be revoked


def list_revocations(conn: Conn) -> list[UUID]:
    return [row["id"] for row in conn.execute("select id from google_revocations order by created_at")]


def lock_revocation(conn: Conn, revocation_id: UUID) -> bytes | None:
    """The encrypted token, or None if it is gone or another run is busy with it."""
    row = conn.execute(
        "select refresh_token_encrypted from google_revocations where id = %s for update skip locked",
        [revocation_id],
    ).fetchone()
    return row and row["refresh_token_encrypted"]


def delete_revocation(conn: Conn, revocation_id: UUID) -> None:
    conn.execute("delete from google_revocations where id = %s", [revocation_id])
