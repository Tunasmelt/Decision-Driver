"""Postgres access. Every query runs with the user's identity set, under a role that row-level security binds."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from howsure.config import required


@cache
def _pool() -> ConnectionPool[Connection[DictRow]]:
    return ConnectionPool(
        required("DATABASE_URL"), min_size=0, max_size=10, open=True, kwargs={"row_factory": dict_row}
    )


def close() -> None:
    if _pool.cache_info().currsize:
        _pool().close()
        _pool.cache_clear()


@contextmanager
def as_user(user_id: UUID) -> Iterator[Connection[DictRow]]:
    """One transaction in which row-level security sees `user_id` as app.user_id."""
    with _pool().connection() as conn:
        conn.execute("select set_config('app.user_id', %s, true)", [str(user_id)])
        yield conn


@contextmanager
def as_nobody() -> Iterator[Connection[DictRow]]:
    """One transaction without a user: row-level security shows it no user rows."""
    with _pool().connection() as conn:
        yield conn
