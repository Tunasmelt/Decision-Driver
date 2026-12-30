"""Fixtures for tests of the API against a real Postgres.

A test file takes them with `database = real_database.database` and so on, and then has a database of its own.
TEST_DATABASE_URL is an admin address on a disposable Postgres. A new database is made there and dropped again.
"""

import os
import secrets
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from fastapi import Header
from fastapi.testclient import TestClient
from howsure.api.auth import SignedIn, signed_in
from howsure.main import app
from howsure.store import db
from howsure.store.migrate import migrate
from psycopg.rows import dict_row

# The parts of Neon's sign-in tables that the migrations name.
SIGN_IN_TABLES = """
create schema neon_auth;
create table neon_auth."user" (id uuid primary key, name text not null, email text not null);
create table neon_auth."session" (
    id uuid primary key, "userId" uuid, "userAgent" text, "createdAt" timestamptz, "expiresAt" timestamptz
);
create table neon_auth.account (id uuid primary key, "userId" uuid);
create table neon_auth.verification (id uuid primary key, value text);
"""


@dataclass(frozen=True)
class Database:
    admin_url: str
    api_url: str

    def rows(self, sql: str, params: object = None) -> list[dict]:
        """Runs as the database owner, who sees every row."""
        with psycopg.connect(self.admin_url, row_factory=dict_row, autocommit=True) as conn:
            cursor = conn.execute(sql, params)
            return cursor.fetchall() if cursor.description else []

    def rows_as_api(self, sql: str, user_id: UUID | None) -> list[dict]:
        """Runs as the API's own role, for this user or for nobody."""
        with psycopg.connect(self.api_url, row_factory=dict_row) as conn:
            if user_id is not None:
                conn.execute("select set_config('app.user_id', %s, true)", [str(user_id)])
            return conn.execute(sql).fetchall()


@pytest.fixture(scope="module")
def database() -> Iterator[Database]:
    admin = os.environ.get("TEST_DATABASE_URL")
    if not admin:
        pytest.fail("TEST_DATABASE_URL is not set. Run scripts/dev-setup.sh", pytrace=False)
    name, password = f"howsure_u_{secrets.token_hex(4)}", "only-for-tests"
    parts = urlsplit(admin)
    host = parts.netloc.rpartition("@")[2]

    def url(netloc: str) -> str:
        return urlunsplit((parts.scheme, netloc, f"/{name}", parts.query, ""))

    made = Database(url(parts.netloc), url(f"howsure_api:{password}@{host}"))
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(
            "do $$ begin create role howsure_api;"
            " exception when duplicate_object or unique_violation then null; end $$"
        )
        conn.execute(
            "alter role howsure_api login nosuperuser nobypassrls nocreatedb nocreaterole"
            f" password '{password}'"
        )
        conn.execute(f"create database {name}")
    try:
        made.rows(SIGN_IN_TABLES)
        migrate(made.admin_url)
        with pytest.MonkeyPatch.context() as patch:
            db.close()
            patch.setenv("DATABASE_URL", made.api_url)
            yield made
            db.close()
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(f"drop database {name} with (force)")


@dataclass(frozen=True)
class Person:
    id: UUID
    client: TestClient

    def ask(self, method: str, path: str, **body: object) -> httpx.Response:
        return self.client.request(
            method, f"/v1{path}", json=body or None, headers={"x-test-user": str(self.id)}
        )


@pytest.fixture
def person(database: Database) -> Iterator[Callable[..., Person]]:
    """person(**profile) is somebody new. Only the sign-in check is replaced: a header says who is asking."""

    def who_asks(x_test_user: Annotated[UUID, Header()]) -> SignedIn:
        return SignedIn(x_test_user, x_test_user)

    def make(**profile: str) -> Person:
        new = Person(uuid4(), TestClient(app))
        database.rows(
            'insert into neon_auth."user" (id, name, email) values (%s, %s, %s)',
            [new.id, "Sam", "sam@example.com"],
        )
        response = new.ask("PATCH", "/profile", **{"time_zone": "Europe/Berlin"} | profile)
        assert response.status_code == 200, response.text
        return new

    app.dependency_overrides[signed_in] = who_asks
    yield make
    del app.dependency_overrides[signed_in]


@pytest.fixture(params=["row-level security on", "queries alone"])
def each_guard(request: pytest.FixtureRequest, database: Database) -> Iterator[None]:
    """The queries name the user and row-level security checks it again, so one would hide that the other is gone."""
    if request.param == "row-level security on":
        yield
        return
    # Only what the migrations turned on is turned on again, so that this can't hide that they forgot a table.
    protected = database.rows(
        "select relname as name from pg_class"
        " where relnamespace = 'public'::regnamespace and relkind = 'r' and relrowsecurity"
    )
    for table in protected:
        database.rows(f"alter table {table['name']} disable row level security")
    yield
    for table in protected:
        database.rows(f"alter table {table['name']} enable row level security")
