"""FEAT-002: Core tasks. One test per acceptance line and edge case. Interface: docs/interfaces/FEAT-002.md."""

import importlib
import random
import re
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
import pytest
from playwright.sync_api import Locator, Page, expect

# Overdue on any day the tests run, in every time zone.
LONG_AGO = "2020-01-15"


def wait_until(is_true: Callable[[], bool], what: str, seconds: float = 10) -> None:
    deadline = time.monotonic() + seconds
    while not is_true():
        assert time.monotonic() < deadline, f"still not true after {seconds} s: {what}"
        time.sleep(0.1)


# API


def user_in(api: httpx.Client, make_user, time_zone: str = "Europe/Berlin"):
    user = make_user()
    response = api.patch("/v1/profile", json={"time_zone": time_zone}, headers=user.headers)
    assert response.status_code == 200, response.text
    return user


def add_task(api: httpx.Client, user, title: str, **fields: object) -> dict:
    body = {"title": title, "status": "todo"} | fields
    response = api.post("/v1/tasks", json=body, headers=user.headers)
    assert response.status_code == 201, response.text
    return response.json()


def change_task(api: httpx.Client, user, task_id: str, **fields: object) -> dict:
    response = api.patch(f"/v1/tasks/{task_id}", json=fields, headers=user.headers)
    assert response.status_code == 200, response.text
    return response.json()


def open_task(api: httpx.Client, user, task_id: str) -> dict:
    response = api.get(f"/v1/tasks/{task_id}", headers=user.headers)
    assert response.status_code == 200, response.text
    return response.json()


def task_status_code(api: httpx.Client, user, task_id: str) -> int:
    return api.get(f"/v1/tasks/{task_id}", headers=user.headers).status_code


def default_list(api: httpx.Client, user) -> list[dict]:
    response = api.get("/v1/tasks", headers=user.headers)
    assert response.status_code == 200, response.text
    return response.json()


def assert_rejected_with_a_message(response: httpx.Response, what: str) -> None:
    assert response.status_code == 422, f"{what}: {response.status_code} {response.text}"
    message = response.json()["detail"]
    assert isinstance(message, str) and len(message.split()) > 2, f"not a readable message: {message!r}"


def in_short(task: dict) -> dict:
    """A Task as other Tasks list it in `blocked_by` and `subtasks`."""
    return {key: task[key] for key in ("id", "title", "status")}


# Database


def saved_titles(database, user) -> list[str]:
    rows = database.rows("select title from tasks where user_id = %s", [user.id])
    return sorted(row["title"] for row in rows)


# Ranking


def ranking_module():
    name = "howsure.domain.ranking"
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as error:
        if error.name != name:
            raise
        pytest.fail(f"{name} does not exist yet", pytrace=False)


# The fixture's moment: a Wednesday at 14:00 in Berlin, which is 13:00 UTC, with an hour of free time left.
NOW = datetime(2026, 12, 30, 14, 0, tzinfo=ZoneInfo("Europe/Berlin"))
FREE_MINUTES = 60
YESTERDAY, TODAY, TOMORROW = date(2026, 12, 29), date(2026, 12, 30), date(2026, 12, 31)
IN_7_DAYS, IN_8_DAYS = date(2027, 1, 6), date(2027, 1, 7)

# In the documented order. The comment names the line of the ranking rule that puts a Task below the one before it.
# Wherever a later line can, it says the opposite, so comparing the lines in another order gives another result.
RANKING_FIXTURE: list[tuple[str, dict]] = [
    ("pinned", {"pinned": True, "age": 0}),
    # 2: pinned before not pinned
    ("overdue since 13:59 today, P1", {"due_date": TODAY, "due_time": clock(13, 59), "priority": 1}),
    # 4: Priority
    ("overdue since yesterday, P2", {"due_date": YESTERDAY, "priority": 2, "estimate_minutes": 5}),
    # 4: no Priority last
    ("overdue, no Priority", {"due_date": date(2026, 12, 1), "estimate_minutes": 5, "age": 9}),
    # 3: overdue before due today
    ("due today at 14:01, P1", {"due_date": TODAY, "due_time": clock(14, 1), "priority": 1}),
    # 4: Priority
    ("due today, P2", {"due_date": TODAY, "priority": 2, "estimate_minutes": 5}),
    # 3: due today before everything else
    ("P1, no due date", {"priority": 1, "age": 0}),
    # 4: Priority, before the due date counts
    ("P2, due in 7 days, 5 min", {"priority": 2, "due_date": IN_7_DAYS, "estimate_minutes": 5}),
    # 7: both are due in the next 7 days, so the estimate decides and not the date
    ("P2, due tomorrow, no estimate", {"priority": 2, "due_date": TOMORROW}),
    # 5: next 7 days before later
    ("P2, due in 8 days, 30 min", {"priority": 2, "due_date": IN_8_DAYS, "estimate_minutes": 30}),
    # 5: no due date last
    ("P2, no due date, 5 min", {"priority": 2, "estimate_minutes": 5}),
    # 4: Priority
    ("P3, due tomorrow", {"priority": 3, "due_date": TOMORROW, "estimate_minutes": 5}),
    # 4: Priority
    ("P4, no due date", {"priority": 4, "age": 0}),
    # 4: no Priority last
    ("due tomorrow, no estimate", {"due_date": TOMORROW, "age": 0}),
    # 5: no due date last
    ("20 min", {"estimate_minutes": 20, "age": 0}),
    # 7: shorter estimate first
    ("60 min, just fits", {"estimate_minutes": 60, "age": 2}),
    # 6: an estimate that fits before one that does not
    ("61 min, does not fit", {"estimate_minutes": 61, "age": 3}),
    # 7: no estimate last
    ("nothing set, older", {"age": 4}),
    # 8: older Task first
    ("nothing set, newer", {"age": 1, "id": 10}),
    # equal on all eight lines: ordered by id
    ("nothing set, newer, higher id", {"age": 1, "id": 900}),
    # 1: unblocked before blocked
    ("blocked, pinned", {"blocked": True, "pinned": True}),
    # 2: pinned before not pinned
    ("blocked, overdue, P1", {"blocked": True, "due_date": YESTERDAY, "priority": 1, "estimate_minutes": 5}),
]


def ranked_task(ranking, *, id: int, age: int = 1, **fields: object):
    """A Task that is `age` days old, with nothing set except the given fields."""
    nothing_set = {
        "blocked": False,
        "pinned": False,
        "due_date": None,
        "due_time": None,
        "estimate_minutes": None,
        "priority": None,
    }
    created_at = datetime(2026, 11, 30, 9, 0, tzinfo=UTC) - timedelta(days=age)
    return ranking.RankedTask(id=UUID(int=id), created_at=created_at, **nothing_set | fields)


# Web


def open_page(page: Page, path: str) -> None:
    # Waits until the page's scripts have settled, so that typing and clicking reach a working form.
    page.goto(path, wait_until="networkidle")


def sign_in_on_web(page: Page, user) -> None:
    open_page(page, "/auth/sign-in")
    page.get_by_label("Email", exact=True).fill(user.email)
    page.get_by_label("Password", exact=True).fill(user.password)
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page).to_have_url(re.compile(r"/today(\?|$)"), timeout=10_000)


def task_list(page: Page) -> Locator:
    return page.get_by_role("list", name="Tasks", exact=True)


def task_link(page: Page, title: str) -> Locator:
    return task_list(page).get_by_role("link", name=title, exact=True)


# REQ-009


def test_REQ_009_a_task_saved_with_every_field_returns_the_same_values_when_opened_again(api, make_user):
    # 02:30 in India is still the day before in UTC, so a date that is not kept in the user's zone shows up.
    user = user_in(api, make_user, "Asia/Kolkata")
    first, second = add_task(api, user, "Ask for a quote"), add_task(api, user, "Pick a date")

    def values(task: dict, expected: dict) -> dict:
        return {key: task.get(key) for key in expected}

    saved = {
        "title": "Book the venue",
        "notes": "# Venue\n\n- **Capacity**: 80\n- [Map](https://example.com/map)",
        "due_date": "2031-03-10",
        "due_time": "02:30",
        "estimate_minutes": 45,
        "priority": 2,
        "category": "Events",
        "status": "doing",
        "pinned": True,
    }
    created = add_task(api, user, **saved, blocked_by=[first["id"]])
    assert values(open_task(api, user, created["id"]), saved) == saved
    assert open_task(api, user, created["id"])["blocked_by"] == [in_short(first)]

    edited = {
        "title": "Book the smaller venue",
        "notes": "Call *before* noon",
        "due_date": "2031-07-01",
        "due_time": "23:45",
        "estimate_minutes": 20,
        "priority": 4,
        "category": "Party",
        "status": "todo",
        "pinned": False,
    }
    change_task(api, user, created["id"], **edited, blocked_by=[second["id"]])
    assert values(open_task(api, user, created["id"]), edited) == edited
    assert open_task(api, user, created["id"])["blocked_by"] == [in_short(second)]

    # A change to one field leaves the others alone.
    for change in ({"status": "doing"}, {"status": "done"}, {"status": "dropped"}, {"due_time": None}):
        edited |= change
        change_task(api, user, created["id"], **change)
        assert values(open_task(api, user, created["id"]), edited) == edited, change


def test_REQ_009_b_done_tasks_are_hidden_by_default_and_appear_with_the_done_filter(api, make_user, page):
    user = user_in(api, make_user)
    add_task(api, user, "Water the plants")
    add_task(api, user, "Pay the rent", status="done")
    laundry = add_task(api, user, "Do the laundry")
    sign_in_on_web(page, user)

    open_page(page, "/tasks")
    expect(task_link(page, "Water the plants")).to_be_visible(timeout=10_000)
    expect(task_link(page, "Do the laundry")).to_be_visible()
    expect(task_link(page, "Pay the rent")).to_have_count(0)

    task_list(page).get_by_role("checkbox", name="Complete Do the laundry", exact=True).click()
    wait_until(lambda: open_task(api, user, laundry["id"])["status"] == "done", "the Task is done")
    open_page(page, "/tasks")
    expect(task_link(page, "Water the plants")).to_be_visible(timeout=10_000)
    expect(task_link(page, "Do the laundry")).to_have_count(0)
    expect(task_link(page, "Pay the rent")).to_have_count(0)

    show = page.get_by_role("list", name="Show", exact=True)
    show.get_by_role("link", name="Done", exact=True).click()
    expect(task_link(page, "Pay the rent")).to_be_visible(timeout=10_000)
    expect(task_link(page, "Do the laundry")).to_be_visible()
    expect(task_link(page, "Water the plants")).to_have_count(0)


def test_REQ_009_c_task_without_a_title_is_rejected_with_a_message(api, database, make_user):
    user = user_in(api, make_user)
    kept = add_task(api, user, "Has a title")

    for wrong in ({}, {"title": ""}, {"title": None}):
        response = api.post("/v1/tasks", json=wrong | {"priority": 1}, headers=user.headers)
        assert_rejected_with_a_message(response, f"creating with {wrong}")
    for wrong in ({"title": ""}, {"title": None}):
        response = api.patch(f"/v1/tasks/{kept['id']}", json=wrong, headers=user.headers)
        assert_rejected_with_a_message(response, f"editing with {wrong}")

    assert saved_titles(database, user) == ["Has a title"]


# REQ-010


def test_REQ_010_a_task_with_2_of_3_subtasks_done_shows_2_of_3_done(api, make_user, page):
    user = user_in(api, make_user)
    parent = add_task(api, user, "Plan the trip")
    subtasks = [
        add_task(api, user, title, parent_id=parent["id"])
        for title in ("Book a train", "Find a hotel", "Pack a bag")
    ]
    for subtask in subtasks[:2]:
        change_task(api, user, subtask["id"], status="done")
    sign_in_on_web(page, user)

    open_page(page, "/tasks")
    title = page.get_by_role("link", name="Plan the trip", exact=True)
    item = task_list(page).get_by_role("listitem").filter(has=title)
    expect(item.get_by_text("2/3 done").first).to_be_visible(timeout=10_000)

    open_page(page, f"/tasks/{parent['id']}")
    expect(page.get_by_role("heading", name="Plan the trip", exact=True)).to_be_visible(timeout=10_000)
    expect(page.get_by_text("2/3 done").first).to_be_visible()


def test_REQ_010_b_completing_every_subtask_leaves_the_parent_status_unchanged(api, make_user):
    user = user_in(api, make_user)
    for status in ("todo", "doing"):
        parent = add_task(api, user, f"Parent that is {status}", status=status)
        subtasks = [add_task(api, user, f"Subtask {n}", parent_id=parent["id"]) for n in (1, 2, 3)]
        for subtask in subtasks:
            change_task(api, user, subtask["id"], status="done")

        after = open_task(api, user, parent["id"])
        assert [s["status"] for s in after["subtasks"]] == ["done", "done", "done"]
        assert after["status"] == status


def test_REQ_010_c_adding_a_subtask_to_a_subtask_is_rejected(api, database, make_user):
    user = user_in(api, make_user)
    parent = add_task(api, user, "Parent")
    subtask = add_task(api, user, "Subtask", parent_id=parent["id"])
    assert open_task(api, user, subtask["id"])["parent_id"] == parent["id"]

    body = {"title": "Too deep", "parent_id": subtask["id"]}
    response = api.post("/v1/tasks", json=body, headers=user.headers)

    assert_rejected_with_a_message(response, "a Subtask of a Subtask")
    assert saved_titles(database, user) == ["Parent", "Subtask"]
    assert open_task(api, user, parent["id"])["subtasks"] == [in_short(subtask)]


# REQ-011


def test_REQ_011_a_task_is_blocked_until_every_blocking_task_is_done_or_dropped(api, make_user):
    user = user_in(api, make_user)
    paint, tiles = add_task(api, user, "Buy paint"), add_task(api, user, "Order tiles")
    free = add_task(api, user, "Call the plumber")
    waiting = add_task(api, user, "Renovate the bathroom", blocked_by=[paint["id"], tiles["id"]])

    def blocked(task: dict) -> bool:
        opened = open_task(api, user, task["id"])["blocked"]
        [listed] = [t["blocked"] for t in default_list(api, user) if t["id"] == task["id"]]
        assert opened is listed, "the list and the Task itself agree"
        return opened

    assert blocked(waiting) is True
    assert blocked(free) is False
    for task, status, still_blocked in (
        (paint, "doing", True),
        (paint, "done", True),
        (tiles, "doing", True),
        (tiles, "dropped", False),
        (paint, "todo", True),
        (paint, "dropped", False),
        (tiles, "done", False),
    ):
        change_task(api, user, task["id"], status=status)
        assert blocked(waiting) is still_blocked, f"after {task['title']} became {status}"


def test_REQ_011_b_dependency_that_forms_a_cycle_is_rejected_and_nothing_is_saved(api, make_user):
    user = user_in(api, make_user)
    other = add_task(api, user, "Not part of the cycle")
    first = add_task(api, user, "First")
    second = add_task(api, user, "Second", blocked_by=[first["id"]])
    third = add_task(api, user, "Third", blocked_by=[second["id"]])

    def everything() -> list[dict]:
        return [open_task(api, user, task["id"]) for task in (other, first, second, third)]

    before = everything()
    assert [[b["title"] for b in task["blocked_by"]] for task in before] == [[], [], ["First"], ["Second"]]

    for what, blockers in (
        ("blocked by itself", [first]),
        ("a cycle of two", [second]),
        ("a cycle of three", [third]),
        ("a cycle next to a good dependency", [other, third]),
    ):
        body = {"title": "Changed", "blocked_by": [task["id"] for task in blockers]}
        response = api.patch(f"/v1/tasks/{first['id']}", json=body, headers=user.headers)
        assert_rejected_with_a_message(response, what)
        assert everything() == before, what


# REQ-012


def test_REQ_012_a_pinning_moves_a_task_above_every_unpinned_one_and_unpinning_puts_it_back(
    api, make_user, page
):
    user = user_in(api, make_user)
    add_task(api, user, "Priority 3", priority=3)
    add_task(api, user, "Priority 2", priority=2)
    add_task(api, user, "Priority 1", priority=1)
    add_task(api, user, "Overdue", priority=1, due_date=LONG_AGO)
    unpinned = ["Overdue", "Priority 1", "Priority 2", "Priority 3"]
    pinned = ["Priority 3", "Overdue", "Priority 1", "Priority 2"]

    def shown() -> list[str]:
        links = [text.strip() for text in task_list(page).get_by_role("link").all_inner_texts()]
        return [text for text in links if text in unpinned]

    def click(name: str) -> None:
        task_list(page).get_by_role("button", name=name, exact=True).click()

    sign_in_on_web(page, user)
    open_page(page, "/tasks")
    wait_until(lambda: shown() == unpinned, "the Tasks are in ranking order")

    click("Pin Priority 3")
    wait_until(lambda: shown() == pinned, "the pinned Task is above every unpinned one")
    open_page(page, "/tasks")
    wait_until(lambda: shown() == pinned, "it is still there when the page is opened again")

    click("Unpin Priority 3")
    wait_until(lambda: shown() == unpinned, "the unpinned Task is back in its place")


def test_REQ_012_b_ranking_fixture_comes_back_in_the_documented_order():
    ranking = ranking_module()
    documented = [name for name, _ in RANKING_FIXTURE]
    # Ids fall as the rank does, so ordering by id alone gives the opposite order.
    tasks = [
        ranked_task(ranking, **{"id": 200 - place} | fields)
        for place, (_, fields) in enumerate(RANKING_FIXTURE)
    ]
    name_of = {task.id: name for task, name in zip(tasks, documented, strict=True)}

    shuffled = [random.Random(seed).sample(tasks, len(tasks)) for seed in range(20)]
    for given in (tasks, tasks[::-1], *shuffled):
        ranked = ranking.rank(given, now=NOW, free_minutes=FREE_MINUTES)
        assert [name_of[task.id] for task in ranked] == documented


def test_REQ_012_c_ranking_the_same_tasks_twice_at_the_same_moment_gives_the_same_order():
    ranking = ranking_module()
    # Three kinds of Task with six of each, which differ only in their id.
    kinds = ({}, {"priority": 2, "estimate_minutes": 30}, {"due_date": TODAY, "due_time": clock(18, 0)})
    tasks = [ranked_task(ranking, id=n + 1, **kinds[n % 3]) for n in range(18)]

    first = ranking.rank(tasks, now=NOW, free_minutes=FREE_MINUTES)

    assert sorted(task.id for task in first) == [task.id for task in tasks], "every Task is ranked once"
    assert ranking.rank(tasks, now=NOW, free_minutes=FREE_MINUTES) == first
    # The database may return the same Tasks in any order.
    for seed in range(20):
        given = random.Random(seed).sample(tasks, len(tasks))
        assert ranking.rank(given, now=NOW, free_minutes=FREE_MINUTES) == first


# Edge cases


def test_EC_1_deleting_a_task_that_blocks_another_unblocks_the_other_task(api, make_user):
    user = user_in(api, make_user)
    paint, tiles = add_task(api, user, "Buy paint"), add_task(api, user, "Order tiles")
    waiting = add_task(api, user, "Renovate the bathroom", blocked_by=[paint["id"], tiles["id"]])
    assert waiting["blocked"] is True

    for deleted, left in ((paint, [in_short(tiles)]), (tiles, [])):
        response = api.delete(f"/v1/tasks/{deleted['id']}", headers=user.headers)
        assert response.status_code == 204, response.text
        assert task_status_code(api, user, deleted["id"]) == 404
        after = open_task(api, user, waiting["id"])
        assert after["blocked_by"] == left
        assert after["blocked"] is bool(left)


def test_EC_2_deleting_a_task_with_subtasks_names_how_many_and_deletes_them_after_confirmation(
    api, make_user, page
):
    user = user_in(api, make_user)
    parent = add_task(api, user, "Plan the trip")
    subtasks = [add_task(api, user, f"Step {n}", parent_id=parent["id"]) for n in (1, 2, 3)]
    other = add_task(api, user, "Another Task")
    other_subtask = add_task(api, user, "Another Subtask", parent_id=other["id"])

    def found(*tasks: dict) -> list[int]:
        return [task_status_code(api, user, task["id"]) for task in tasks]

    sign_in_on_web(page, user)
    open_page(page, f"/tasks/{parent['id']}")
    page.get_by_role("button", name="Delete", exact=True).click()
    dialog = page.get_by_role("dialog").or_(page.get_by_role("alertdialog"))
    expect(dialog).to_be_visible(timeout=10_000)
    expect(dialog).to_contain_text("3 Subtasks")
    assert found(parent, *subtasks) == [200] * 4, "nothing is deleted before the confirmation"

    dialog.get_by_role("button", name="Delete Task", exact=True).click()

    expect(page).to_have_url(re.compile(r"/tasks(\?|$)"), timeout=10_000)
    wait_until(lambda: found(parent, *subtasks) == [404] * 4, "the Task and its Subtasks are deleted")
    assert found(other, other_subtask) == [200, 200]


def test_EC_3_task_with_no_due_date_and_no_estimate_still_gets_a_place_in_the_ranking(api, make_user):
    user = user_in(api, make_user)
    bare = add_task(api, user, "Nothing set")
    assert (bare["due_date"], bare["due_time"], bare["estimate_minutes"]) == (None, None, None)
    overdue = add_task(api, user, "Overdue", due_date=LONG_AGO, estimate_minutes=30)
    add_task(api, user, "Blocked", due_date=LONG_AGO, estimate_minutes=5, blocked_by=[overdue["id"]])
    add_task(api, user, "Priority 4", priority=4, estimate_minutes=30)

    ranked = [task["title"] for task in default_list(api, user)]

    assert ranked == ["Overdue", "Priority 4", "Nothing set", "Blocked"]
