"""The Decision routes against a real Postgres: what only the database, or two requests at once, can show."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Barrier, BrokenBarrierError
from uuid import UUID, uuid4

import psycopg
import pytest
import real_database
from howsure.store import db
from howsure.store import decisions as store
from real_database import Person

database, person, each_guard = real_database.database, real_database.person, real_database.each_guard

WAIT = "Do nothing / wait"
ITEMS = [
    {"section": "risk", "text": "The roof leaks", "likelihood": "low", "impact": "high"},
    {"section": "pro", "text": "Near work", "likelihood": None, "impact": None},
    {"section": "pro", "text": "A garden", "likelihood": None, "impact": None},
]


def changed(who: Person, method: str, path: str, **body: object) -> dict:
    response = who.ask(method, f"/decisions{path}", **body)
    assert response.is_success, f"{method} {path}: {response.status_code} {response.text}"
    return response.json()


def refused(who: Person, method: str, path: str, **body: object) -> str:
    response = who.ask(method, f"/decisions{path}", **body)
    assert response.status_code == 422, f"{method} {path} {body}: {response.status_code} {response.text}"
    message = response.json()["detail"]
    assert isinstance(message, str), message
    assert len(message.split()) > 2, message
    return message


def add_decision(who: Person, title: str = "Where to live") -> dict:
    return changed(who, "POST", "", title=title, objective="Find a home")


def opened(who: Person, decision: dict) -> dict:
    return changed(who, "GET", f"/{decision['id']}")


def names(decision: dict) -> list[str]:
    return [option["name"] for option in decision["options"]]


def add_full_decision(who: Person, title: str = "Where to live") -> dict:
    """With the Option Flat, the Criterion Cost, a cell that AI filled and an analysis of Flat."""
    path = f"/{add_decision(who, title)['id']}"
    changed(who, "POST", f"{path}/options", name="Flat")
    decision = changed(who, "POST", f"{path}/criteria", name="Cost", weight=4)
    option_id, criterion_id = UUID(decision["options"][0]["id"]), UUID(decision["criteria"][0]["id"])
    with db.as_user(who.id) as conn:
        store.set_score(conn, who.id, option_id, criterion_id, 2, by="ai", reason="Rents are high")
        store.add_analysis_items(conn, who.id, option_id, ITEMS)
    return opened(who, decision)


def test_rows_that_name_only_the_first_columns_can_be_read_and_changed(database, person):
    sam = person()

    def insert(table: str, **values: object) -> UUID:
        columns, slots = ", ".join(["user_id", *values]), ", ".join(["%s"] * (len(values) + 1))
        sql = f"insert into {table} ({columns}) values ({slots}) returning id"
        return database.rows(sql, [sam.id, *values.values()])[0]["id"]

    decision_id = insert("decisions", objective="Find a home")
    option_id = insert("options", decision_id=decision_id, name="Flat")
    criterion_id = insert("criteria", decision_id=decision_id, name="Cost", weight=3)
    insert("scores", option_id=option_id, criterion_id=criterion_id, score=4)

    [listed] = changed(sam, "GET", "")
    decision = changed(sam, "GET", f"/{decision_id}")
    assert listed == {field: decision[field] for field in listed}
    created_at = decision.pop("created_at")
    assert created_at.endswith("Z")
    assert decision == {
        "id": str(decision_id),
        "title": "Find a home",
        "objective": "Find a home",
        "deadline": None,
        "category": None,
        "importance": None,
        "reversibility": None,
        "status": "open",
        "wait_option": False,
        "options": [
            {
                "id": str(option_id),
                "name": "Flat",
                "description": None,
                "rough_cost": None,
                "rough_time": None,
                "is_wait": False,
                "option_score": 80,
                "analysis": [],
            }
        ],
        "criteria": [{"id": str(criterion_id), "name": "Cost", "weight": 3}],
        "scores": [
            {
                "option_id": str(option_id),
                "criterion_id": str(criterion_id),
                "score": 4,
                "reason": None,
                "by": "user",
            }
        ],
        "result": {"best": [], "changes": []},
    }
    assert names(changed(sam, "PATCH", f"/{decision_id}", wait_option=True)) == ["Flat", WAIT]


def test_decisions_are_listed_newest_first_with_their_own_fields_only(person):
    sam = person()
    created = [add_decision(sam, title) for title in ("First", "Second")]
    in_short = ("id", "title", "objective", "deadline", "category", "importance", "reversibility", "status")
    fields = (*in_short, "created_at")
    assert changed(sam, "GET", "") == [{f: decision[f] for f in fields} for decision in reversed(created)]


@pytest.mark.usefixtures("each_guard")
@pytest.mark.parametrize("owner", ["another user", "the same user"])
def test_what_belongs_to_another_decision_is_not_found(person, owner):
    sam = person()
    alex = person() if owner == "another user" else sam
    mine, theirs = add_full_decision(sam, "Mine"), add_full_decision(alex, "Theirs")

    def ids(decision: dict) -> tuple[str, str, str]:
        option = decision["options"][0]
        return option["id"], decision["criteria"][0]["id"], option["analysis"][0]["id"]

    my_option, my_criterion, _ = ids(mine)
    option, criterion, item = ids(theirs)
    in_mine, in_theirs = f"/{mine['id']}", f"/{theirs['id']}"
    attempts = [
        ("PATCH", f"{in_mine}/options/{option}", {"name": "Taken"}),
        ("DELETE", f"{in_mine}/options/{option}", {}),
        ("PATCH", f"{in_mine}/criteria/{criterion}", {"weight": 1}),
        ("DELETE", f"{in_mine}/criteria/{criterion}", {}),
        ("PUT", f"{in_mine}/scores/{option}/{criterion}", {"score": 5}),
        ("PUT", f"{in_mine}/scores/{my_option}/{criterion}", {"score": 5}),
        ("PUT", f"{in_mine}/scores/{option}/{my_criterion}", {"score": 5}),
        ("PUT", f"{in_mine}/scores/{option}/{criterion}", {"score": None}),
        ("PATCH", f"{in_mine}/analysis/{item}", {"text": "Taken"}),
        ("DELETE", f"{in_mine}/analysis/{item}", {}),
    ]
    if owner == "another user":
        attempts += [
            ("GET", in_theirs, {}),
            ("PATCH", in_theirs, {"title": "Taken"}),
            ("POST", f"{in_theirs}/options", {"name": "Mine"}),
            ("PATCH", f"{in_theirs}/options/{option}", {"name": "Taken"}),
            ("DELETE", f"{in_theirs}/options/{option}", {}),
            ("POST", f"{in_theirs}/criteria", {"name": "Mine"}),
            ("PATCH", f"{in_theirs}/criteria/{criterion}", {"weight": 1}),
            ("DELETE", f"{in_theirs}/criteria/{criterion}", {}),
            ("PUT", f"{in_theirs}/scores/{option}/{criterion}", {"score": 5}),
            ("PATCH", f"{in_theirs}/analysis/{item}", {"text": "Taken"}),
            ("DELETE", f"{in_theirs}/analysis/{item}", {}),
        ]
        assert [decision["title"] for decision in changed(sam, "GET", "")] == ["Mine"]

    for method, path, body in attempts:
        response = sam.ask(method, f"/decisions{path}", **body)
        assert response.status_code == 404, f"{method} {path}: {response.status_code} {response.text}"
        assert "doesn't exist" in response.json()["detail"]
    assert opened(sam, mine) == mine
    assert opened(alex, theirs) == theirs


def test_an_unknown_id_is_not_found(person):
    sam = person()
    path = f"/decisions/{add_decision(sam)['id']}"
    for kind in ("options", "criteria", "analysis"):
        assert sam.ask("DELETE", f"{path}/{kind}/{uuid4()}").status_code == 404, kind
    assert sam.ask("GET", f"/decisions/{uuid4()}").status_code == 404


def test_the_analysis_items_of_another_user_are_hidden_and_refused_by_the_database(database, person):
    people = [person(), person()]
    for each in people:
        add_full_decision(each)
    everyone = "select distinct user_id from analysis_items"
    assert {row["user_id"] for row in database.rows(everyone)} >= {each.id for each in people}

    for each in people:
        assert database.rows_as_api(everyone, each.id) == [{"user_id": each.id}]
    assert database.rows_as_api(everyone, None) == []

    sam, alex = people
    [option] = database.rows("select id from options where user_id = %s and not is_wait", [alex.id])
    planted = (
        "insert into analysis_items (user_id, option_id, section, text)"
        f" values ('{alex.id}', '{option['id']}', 'pro', 'Planted') returning id"
    )
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        database.rows_as_api(planted, sam.id)


@pytest.mark.parametrize(("kind", "most", "first"), [("options", 6, 4), ("criteria", 20, 19)])
def test_two_requests_at_once_cannot_pass_a_limit(database, person, monkeypatch, kind, most, first):
    sam = person()
    path = f"/{add_decision(sam)['id']}/{kind}"  # "Do nothing / wait" is the fifth Option.
    for n in range(first):
        changed(sam, "POST", path, name=f"Number {n}")

    both_have_checked = Barrier(2)
    read = getattr(store, f"list_{kind}")

    def read_and_wait_for_the_other(*args):
        found = read(*args)
        # Changes that run one after the other never meet here, and then the wait ends by itself.
        with suppress(BrokenBarrierError):
            both_have_checked.wait(timeout=1)
        return found

    monkeypatch.setattr(store, f"list_{kind}", read_and_wait_for_the_other)

    def add(name: str) -> int:
        return sam.ask("POST", f"/decisions{path}", name=name).status_code

    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(add, ("One", "Two")))

    assert sorted(answers) == [201, 422]
    assert len(database.rows(f"select id from {kind} where user_id = %s", [sam.id])) == most


def test_do_nothing_wait_can_be_changed_and_switched_off_but_not_deleted(person):
    sam = person()
    path = f"/{add_full_decision(sam)['id']}"
    decision = opened(sam, {"id": path[1:]})
    wait, criterion = decision["options"][1]["id"], decision["criteria"][0]["id"]
    refused(sam, "DELETE", f"{path}/options/{wait}")
    changed(sam, "PATCH", f"{path}/options/{wait}", rough_cost="Nothing")
    before = changed(sam, "PUT", f"{path}/scores/{wait}/{criterion}", score=5)
    assert [(o["name"], o["rough_cost"], o["option_score"]) for o in before["options"]] == [
        ("Flat", None, 40),
        (WAIT, "Nothing", 100),
    ]
    assert before["result"]["best"] == [wait]

    off = changed(sam, "PATCH", path, wait_option=False)
    assert names(off) == ["Flat"]
    assert wait not in {score["option_id"] for score in off["scores"]}
    assert off["result"] == {"best": [], "changes": []}
    assert changed(sam, "PATCH", path, wait_option=True) == before


def test_options_keep_the_order_they_were_added_in_with_do_nothing_wait_last(person):
    sam = person()
    path = f"/{add_decision(sam)['id']}"
    for name in ("Zoo", "Alley", "Mill"):
        decision = changed(sam, "POST", f"{path}/options", name=name)
    changed(sam, "PATCH", f"{path}/options/{decision['options'][0]['id']}", name="Zoo again")
    assert names(opened(sam, decision)) == ["Zoo again", "Alley", "Mill", WAIT]


def test_a_cell_that_the_user_sets_is_the_users_and_can_be_emptied(person):
    sam = person()
    decision = add_full_decision(sam)
    [cell] = decision["scores"]
    assert (cell["score"], cell["by"], cell["reason"]) == (2, "ai", "Rents are high")
    path = f"/{decision['id']}/scores/{cell['option_id']}/{cell['criterion_id']}"

    # The same score, but now it is the user's.
    assert changed(sam, "PUT", path, score=2)["scores"] == [cell | {"by": "user", "reason": None}]
    assert changed(sam, "PUT", path, score=None)["scores"] == []
    assert changed(sam, "PUT", path, score=None)["scores"] == []


def test_deleting_an_option_or_a_criterion_takes_its_cells_and_items_along(database, person):
    sam = person()
    decision = add_full_decision(sam)
    path = f"/{decision['id']}"
    assert changed(sam, "DELETE", f"{path}/criteria/{decision['criteria'][0]['id']}")["scores"] == []
    assert names(changed(sam, "DELETE", f"{path}/options/{decision['options'][0]['id']}")) == [WAIT]
    for table in ("scores", "analysis_items"):
        assert database.rows(f"select id from {table} where user_id = %s", [sam.id]) == []


def test_an_analysis_item_is_changed_and_deleted_alone(person):
    sam = person()
    decision = add_full_decision(sam)
    items = decision["options"][0]["analysis"]
    assert [{field: item[field] for field in ITEMS[0]} for item in items] == ITEMS
    assert not any(item["edited"] for item in items)
    risk, near, garden = items
    path = f"/{decision['id']}/analysis"

    for body in ({"text": " "}, {"text": "x" * 1001}, {"likelihood": None}, {"impact": "certain"}):
        refused(sam, "PATCH", f"{path}/{risk['id']}", **body)
    refused(sam, "PATCH", f"{path}/{near['id']}", likelihood="low")
    assert opened(sam, decision) == decision

    changed(sam, "PATCH", f"{path}/{risk['id']}", likelihood="medium")
    changed(sam, "PATCH", f"{path}/{near['id']}", text="Near the office", likelihood=None, impact=None)
    changed(sam, "DELETE", f"{path}/{garden['id']}")
    assert opened(sam, decision)["options"][0]["analysis"] == [
        risk | {"likelihood": "medium", "edited": True},
        near | {"text": "Near the office", "edited": True},
    ]


def test_wrong_values_get_a_sentence_and_nothing_is_saved(person):
    sam = person()
    decision = add_full_decision(sam)
    path = f"/{decision['id']}"
    option, criterion = (f"{path}/{kind}/{decision[kind][0]['id']}" for kind in ("options", "criteria"))
    cell = f"{path}/scores/{decision['options'][0]['id']}/{decision['criteria'][0]['id']}"
    right = {"title": "Another", "objective": "Something"}

    for method, where, body in (
        ("POST", "", {"title": "Only a title"}),
        ("POST", "", right | {"category": "fun"}),
        ("POST", "", right | {"deadline": "soon"}),
        ("PATCH", path, {"title": "New", "importance": "highest"}),
        ("PATCH", path, {"title": "New", "wait_option": None}),
        ("POST", f"{path}/options", {"description": "No name"}),
        ("PATCH", option, {"name": ""}),
        ("POST", f"{path}/criteria", {"weight": 3}),
        ("POST", f"{path}/criteria", {"name": "Space", "weight": None}),
        ("PATCH", criterion, {"name": "New", "weight": 6}),
        ("PUT", cell, {"score": 0}),
        ("PUT", cell, {"score": 6}),
    ):
        refused(sam, method, where, **body)
    assert len(changed(sam, "GET", "")) == 1
    assert opened(sam, decision) == decision


def test_optional_fields_can_be_set_and_cleared_and_a_criterion_weighs_3_unless_told(person):
    sam = person()
    path = f"/{add_decision(sam)['id']}"
    values = {"deadline": "2031-03-10", "category": "money", "importance": "low", "reversibility": "hard"}
    decision = changed(sam, "PATCH", path, **values)
    assert {field: decision[field] for field in values} == values
    cleared = changed(sam, "PATCH", path, **dict.fromkeys(values))
    assert [cleared[field] for field in values] == [None] * len(values)
    assert changed(sam, "POST", f"{path}/criteria", name="Cost")["criteria"][0]["weight"] == 3
