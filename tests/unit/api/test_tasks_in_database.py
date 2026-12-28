"""The Task routes against a real Postgres: what only the database, or two requests at once, can show.

TEST_DATABASE_URL is an admin address on a disposable Postgres. A new database is made there and dropped again.
"""

import os
import secrets
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from threading import Barrier, BrokenBarrierError
from typing import Annotated
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi import Header
from fastapi.testclient import TestClient
from howsure.api.auth import SignedIn, signed_in
from howsure.domain import ranking
from howsure.flows import tasks as flow
from howsure.main import app
from howsure.store import db
from howsure.store import tasks as store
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

    def ask(self, method: str, path: str, **body: object):
        return self.client.request(
            method, f"/v1{path}", json=body or None, headers={"x-test-user": str(self.id)}
        )

    def add(self, title: str, **fields: object) -> dict:
        response = self.ask("POST", "/tasks", title=title, **fields)
        assert response.status_code == 201, response.text
        return response.json()

    def titles(self) -> list[str]:
        response = self.ask("GET", "/tasks")
        assert response.status_code == 200, response.text
        return [task["title"] for task in response.json()]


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
        " where oid in ('tasks'::regclass, 'task_blockers'::regclass) and relrowsecurity"
    )
    for table in protected:
        database.rows(f"alter table {table['name']} disable row level security")
    yield
    for table in protected:
        database.rows(f"alter table {table['name']} enable row level security")


def test_two_changes_at_once_cannot_add_up_to_a_cycle(database, person, monkeypatch):
    sam = person()
    first, second = sam.add("First"), sam.add("Second")
    both_have_checked = Barrier(2)
    check = store.is_blocked_through

    def check_and_wait_for_the_other(*args):
        found = check(*args)
        # Changes that run one after the other never meet here, and then the wait ends by itself.
        with suppress(BrokenBarrierError):
            both_have_checked.wait(timeout=1)
        return found

    monkeypatch.setattr(store, "is_blocked_through", check_and_wait_for_the_other)

    def block(task: dict, blocker: dict) -> int:
        return sam.ask("PATCH", f"/tasks/{task['id']}", blocked_by=[blocker["id"]]).status_code

    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(block, (first, second), (second, first)))

    assert sorted(answers) == [200, 422]
    assert len(database.rows("select task_id from task_blockers where user_id = %s", [sam.id])) == 1


@pytest.mark.usefixtures("each_guard")
def test_the_task_of_another_user_is_not_found(person):
    sam, alex = person(), person()
    sam.add("Mine")
    theirs = alex.add("Theirs")

    for method, body in (("GET", {}), ("PATCH", {"title": "Taken"}), ("DELETE", {})):
        assert sam.ask(method, f"/tasks/{theirs['id']}", **body).status_code == 404, method

    assert sam.titles() == ["Mine"]
    assert alex.ask("GET", f"/tasks/{theirs['id']}").json() == theirs


@pytest.mark.usefixtures("each_guard")
@pytest.mark.parametrize("field", ["parent_id", "blocked_by"])
def test_the_task_of_another_user_is_refused_as_a_parent_or_blocker(person, field):
    sam, alex = person(), person()
    mine, theirs = sam.add("Mine"), alex.add("Theirs")
    value = theirs["id"] if field == "parent_id" else [theirs["id"]]

    refused = [sam.ask("POST", "/tasks", title="New", **{field: value})]
    if field == "blocked_by":
        refused.append(sam.ask("PATCH", f"/tasks/{mine['id']}", title="Changed", blocked_by=value))

    for response in refused:
        assert response.status_code == 422, response.text
        assert "doesn't exist" in response.json()["detail"]
    assert sam.titles() == ["Mine"]
    assert alex.ask("GET", f"/tasks/{theirs['id']}").json() == theirs


def test_the_blocking_links_of_another_user_are_hidden_by_the_database(database, person):
    people = [person(), person()]
    for each in people:
        each.add("Waiting", blocked_by=[each.add("Blocker")["id"]])
    everyone = "select user_id from task_blockers"
    assert {row["user_id"] for row in database.rows(everyone)} >= {each.id for each in people}

    for each in people:
        assert database.rows_as_api(everyone, each.id) == [{"user_id": each.id}]
    assert database.rows_as_api(everyone, None) == []


def test_the_list_is_ranked_with_the_time_zone_and_free_minutes_of_the_profile(person, monkeypatch):
    # 01:30 on 11 March in India, where 30 of the working minutes are left. In UTC it is still 10 March.
    moment = datetime.fromisoformat("2031-03-10T20:00:00+00:00")
    sam = person(time_zone="Asia/Kolkata", work_start="01:00", work_end="02:00")
    sam.add("Priority 1", priority=1)
    sam.add("Due today in India", due_date="2031-03-11")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment.astimezone(tz)

    # Spied on, because the shorter estimate always wins in the end: free minutes never show in the order.
    free_minutes = []
    rank = ranking.rank

    def spy(tasks, **given):
        free_minutes.append(given["free_minutes"])
        return rank(tasks, **given)

    monkeypatch.setattr(flow, "datetime", Clock)
    monkeypatch.setattr(ranking, "rank", spy)

    assert sam.titles() == ["Due today in India", "Priority 1"]
    assert free_minutes == [30]
