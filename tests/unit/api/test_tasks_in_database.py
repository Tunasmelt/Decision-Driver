"""The Task routes against a real Postgres: what only the database, or two requests at once, can show."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime
from threading import Barrier, BrokenBarrierError

import pytest
import real_database
from howsure.domain import ranking
from howsure.flows import tasks as flow
from howsure.store import tasks as store
from real_database import Person

database, person, each_guard = real_database.database, real_database.person, real_database.each_guard


def add(who: Person, title: str, **fields: object) -> dict:
    response = who.ask("POST", "/tasks", title=title, **fields)
    assert response.status_code == 201, response.text
    return response.json()


def titles(who: Person) -> list[str]:
    response = who.ask("GET", "/tasks")
    assert response.status_code == 200, response.text
    return [task["title"] for task in response.json()]


def test_two_changes_at_once_cannot_add_up_to_a_cycle(database, person, monkeypatch):
    sam = person()
    first, second = add(sam, "First"), add(sam, "Second")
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
    add(sam, "Mine")
    theirs = add(alex, "Theirs")

    for method, body in (("GET", {}), ("PATCH", {"title": "Taken"}), ("DELETE", {})):
        assert sam.ask(method, f"/tasks/{theirs['id']}", **body).status_code == 404, method

    assert titles(sam) == ["Mine"]
    assert alex.ask("GET", f"/tasks/{theirs['id']}").json() == theirs


@pytest.mark.usefixtures("each_guard")
@pytest.mark.parametrize("field", ["parent_id", "blocked_by"])
def test_the_task_of_another_user_is_refused_as_a_parent_or_blocker(person, field):
    sam, alex = person(), person()
    mine, theirs = add(sam, "Mine"), add(alex, "Theirs")
    value = theirs["id"] if field == "parent_id" else [theirs["id"]]

    refused = [sam.ask("POST", "/tasks", title="New", **{field: value})]
    if field == "blocked_by":
        refused.append(sam.ask("PATCH", f"/tasks/{mine['id']}", title="Changed", blocked_by=value))

    for response in refused:
        assert response.status_code == 422, response.text
        assert "doesn't exist" in response.json()["detail"]
    assert titles(sam) == ["Mine"]
    assert alex.ask("GET", f"/tasks/{theirs['id']}").json() == theirs


def test_the_blocking_links_of_another_user_are_hidden_by_the_database(database, person):
    people = [person(), person()]
    for each in people:
        add(each, "Waiting", blocked_by=[add(each, "Blocker")["id"]])
    everyone = "select user_id from task_blockers"
    assert {row["user_id"] for row in database.rows(everyone)} >= {each.id for each in people}

    for each in people:
        assert database.rows_as_api(everyone, each.id) == [{"user_id": each.id}]
    assert database.rows_as_api(everyone, None) == []


def test_the_list_is_ranked_with_the_time_zone_and_free_minutes_of_the_profile(person, monkeypatch):
    # 01:30 on 11 March in India, where 30 of the working minutes are left. In UTC it is still 10 March.
    moment = datetime.fromisoformat("2031-03-10T20:00:00+00:00")
    sam = person(time_zone="Asia/Kolkata", work_start="01:00", work_end="02:00")
    add(sam, "Priority 1", priority=1)
    add(sam, "Due today in India", due_date="2031-03-11")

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

    assert titles(sam) == ["Due today in India", "Priority 1"]
    assert free_minutes == [30]
