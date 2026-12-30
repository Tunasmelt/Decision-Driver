"""The two AI routes against a real Postgres and a local stand-in for the AI service."""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier, BrokenBarrierError

import fake_ai
import psycopg
import pytest
import real_database
from fake_ai import Reply, Request, generated
from howsure.ai import adapter
from howsure.store import decisions as store
from real_database import Person

database, person, each_guard = real_database.database, real_database.person, real_database.each_guard
ai = fake_ai.ai

SECRET = "Quit my job in secret"
COST = Decimal("0.0165")  # Of one analysis with the usage of fake_ai.


def analysis(request: Request, word: str = "first", score: int = 3) -> dict:
    return {
        "options": [
            {
                "option": option["option"],
                "pros": [f"{word} pro"],
                "cons": [f"{word} con"],
                "risks": [{"text": f"{word} risk", "likelihood": "low", "impact": "high"}],
                "short_term": f"{word} soon",
                "long_term": f"{word} later",
                "cost_benefit": f"{word} worth",
                "questions": [f"{word} question"],
                "scores": [
                    {"criterion": c["criterion"], "score": score, "reason": f"{word} reason"}
                    for c in request.data["criteria"]
                ],
            }
            for option in request.data["options"]
        ]
    }


def valid(word: str = "first", score: int = 3) -> Callable[[Request], Reply]:
    return lambda request: generated(analysis(request, word, score))


def suggested(*names: str) -> Callable[[Request], Reply]:
    return lambda _: generated({"criteria": [{"name": name, "reason": "It matters"} for name in names]})


def invalid(_: Request) -> Reply:
    return generated("Sorry, no.")


def changed(who: Person, method: str, path: str, **body: object) -> dict:
    response = who.ask(method, f"/decisions{path}", **body)
    assert response.is_success, f"{method} {path}: {response.status_code} {response.text}"
    return response.json()


def add_decision(who: Person) -> dict:
    """With the Options Flat, House and "do nothing / wait", and the Criteria Cost and Space."""
    path = f"/{changed(who, 'POST', '', title=SECRET, objective='Be happy', deadline='2031-03-10')['id']}"
    for name in ("Flat", "House"):
        changed(who, "POST", f"{path}/options", name=name)
    changed(who, "POST", f"{path}/criteria", name="Cost", weight=4)
    return changed(who, "POST", f"{path}/criteria", name="Space")


def ids(decision: dict, kind: str) -> dict[str, str]:
    return {item["name"]: item["id"] for item in decision[kind]}


def texts(decision: dict, option: str) -> list[str]:
    [found] = [o["analysis"] for o in decision["options"] if o["name"] == option]
    return [item["text"] for item in found]


def cells(decision: dict) -> dict[tuple[str, str], tuple]:
    names = {item["id"]: item["name"] for item in decision["options"] + decision["criteria"]}
    return {
        (names[s["option_id"]], names[s["criterion_id"]]): (s["score"], s["by"], s["reason"])
        for s in decision["scores"]
    }


def words(word: str) -> list[str]:
    """The texts of `analysis` in the order of the sections."""
    return [f"{word} {what}" for what in ("pro", "con", "risk", "soon", "later", "worth", "question")]


def calls_of(database, who: Person) -> list[dict]:
    return database.rows(
        "select feature, model, input_tokens, output_tokens, cost_usd, duration_ms from ai_calls"
        " where user_id = %s order by created_at",
        [who.id],
    )


def record_calls(database, who: Person, count: int, dollars: str = "0") -> None:
    database.rows(
        "insert into ai_calls (user_id, feature, model, cost_usd, duration_ms)"
        " select %s, 'decision-analysis', 'gemini-4-neon', %s::numeric, 800 from generate_series(1, %s::int)",
        [who.id, dollars, count],
    )


def assert_problem(response, status: int) -> str:
    assert response.status_code == status, response.text
    message = response.json()["detail"]
    assert len(message.split()) > 2, message
    return message


# What is asked and saved


def test_an_analysis_sends_the_decision_and_saves_the_answer(database, person, ai):
    sam = person()
    decision = add_decision(sam)
    ai.replies.append(valid())
    analysed = changed(sam, "POST", f"/{decision['id']}/analysis")

    nothing = {"description": None, "rough_cost": None, "rough_time": None}
    assert ai.requests[0].data == {
        "title": SECRET,
        "objective": "Be happy",
        "deadline": "2031-03-10",
        "category": None,
        "importance": None,
        "reversibility": None,
        "options": [
            {"option": "option_1", "name": "Flat"} | nothing,
            {"option": "option_2", "name": "House"} | nothing,
            {"option": "option_3", "name": "Do nothing / wait"} | nothing,
        ],
        "criteria": [
            {"criterion": "criterion_1", "name": "Cost", "weight": 4},
            {"criterion": "criterion_2", "name": "Space", "weight": 3},
        ],
    }
    for option in ("Flat", "House", "Do nothing / wait"):
        assert texts(analysed, option) == words("first")
    assert set(cells(analysed).values()) == {(3, "ai", "first reason")}
    assert len(analysed["scores"]) == 6
    assert changed(sam, "GET", f"/{decision['id']}") == analysed

    [call] = calls_of(database, sam)
    assert 0 <= call.pop("duration_ms") < 10_000
    assert call == {
        "feature": "decision-analysis",
        "model": "gemini-4-neon",
        "input_tokens": 500,
        "output_tokens": 1000,
        "cost_usd": COST,
    }


def test_suggestions_are_answered_and_not_saved(database, person, ai):
    sam = person()
    decision = add_decision(sam)
    ai.replies.append(suggested("Light", "Noise"))
    answer = changed(sam, "POST", f"/{decision['id']}/criteria/suggestions")
    assert answer == {
        "suggestions": [
            {"name": "Light", "reason": "It matters"},
            {"name": "Noise", "reason": "It matters"},
        ]
    }
    assert ai.requests[0].data == {
        "title": SECRET,
        "objective": "Be happy",
        "category": None,
        "criteria": ["Cost", "Space"],
    }
    assert changed(sam, "GET", f"/{decision['id']}") == decision
    assert [call["feature"] for call in calls_of(database, sam)] == ["criteria-suggestion"]


def test_a_second_analysis_replaces_only_what_ai_wrote(person, ai):
    sam = person()
    decision = add_decision(sam)
    path = f"/{decision['id']}"
    options, criteria = ids(decision, "options"), ids(decision, "criteria")
    changed(sam, "PUT", f"{path}/scores/{options['Flat']}/{criteria['Cost']}", score=5)
    ai.replies += [valid("first", 2), valid("second", 4)]
    first = changed(sam, "POST", f"{path}/analysis")
    item = first["options"][0]["analysis"][1]
    changed(sam, "PATCH", f"{path}/analysis/{item['id']}", text="My own con")
    changed(sam, "PUT", f"{path}/scores/{options['House']}/{criteria['Cost']}", score=1)

    second = changed(sam, "POST", f"{path}/analysis")
    assert texts(second, "Flat") == ["My own con", *words("second")]
    assert texts(second, "House") == words("second")
    assert cells(second) == {
        ("Flat", "Cost"): (5, "user", None),
        ("House", "Cost"): (1, "user", None),
        ("Flat", "Space"): (4, "ai", "second reason"),
        ("House", "Space"): (4, "ai", "second reason"),
        ("Do nothing / wait", "Cost"): (4, "ai", "second reason"),
        ("Do nothing / wait", "Space"): (4, "ai", "second reason"),
    }


def test_an_option_that_is_off_is_not_sent_and_keeps_its_analysis(person, ai):
    sam = person()
    path = f"/{add_decision(sam)['id']}"
    ai.replies += [valid("first"), valid("second")]
    changed(sam, "POST", f"{path}/analysis")
    changed(sam, "PATCH", path, wait_option=False)
    changed(sam, "POST", f"{path}/analysis")
    assert [option["name"] for option in ai.requests[1].data["options"]] == ["Flat", "House"]
    on_again = changed(sam, "PATCH", path, wait_option=True)
    assert texts(on_again, "House") == words("second")
    assert texts(on_again, "Do nothing / wait") == words("first")


# While the AI is busy


def test_changes_during_the_call_are_kept_and_no_transaction_is_open(database, person, ai):
    sam = person()
    decision = add_decision(sam)
    path = f"/{decision['id']}"
    options, criteria = ids(decision, "options"), ids(decision, "criteria")
    ai.replies.append(valid("first"))
    item = changed(sam, "POST", f"{path}/analysis")["options"][0]["analysis"][0]
    open_transactions = []

    def change_and_answer(request: Request) -> Reply:
        open_transactions.extend(
            database.rows(
                "select query from pg_stat_activity where datname = current_database()"
                " and state like 'idle in transaction%%'"
            )
        )
        changed(sam, "DELETE", f"{path}/options/{options['House']}")
        changed(sam, "DELETE", f"{path}/criteria/{criteria['Space']}")
        changed(sam, "POST", f"{path}/options", name="Boat")
        changed(sam, "POST", f"{path}/criteria", name="Light")
        changed(sam, "PUT", f"{path}/scores/{options['Flat']}/{criteria['Cost']}", score=1)
        changed(sam, "PATCH", f"{path}/analysis/{item['id']}", text="My own pro")
        changed(sam, "PATCH", path, title="Another title")
        return generated(analysis(request, "second"))

    ai.replies.append(change_and_answer)
    analysed = changed(sam, "POST", f"{path}/analysis")
    assert open_transactions == []
    assert analysed["title"] == "Another title"
    assert texts(analysed, "Flat") == ["My own pro", *words("second")]
    assert texts(analysed, "Boat") == []
    assert cells(analysed) == {
        ("Flat", "Cost"): (1, "user", None),
        ("Do nothing / wait", "Cost"): (3, "ai", "second reason"),
    }


def test_an_account_that_is_deleted_during_the_call_leaves_nothing_behind(database, person, ai):
    sam = person()
    decision = add_decision(sam)

    def delete_and_answer(request: Request) -> Reply:
        database.rows('delete from neon_auth."user" where id = %s', [sam.id])
        for table in ("decisions", "ai_calls"):
            database.rows(f"delete from {table} where user_id = %s", [sam.id])
        return generated(analysis(request))

    ai.replies.append(delete_and_answer)
    assert sam.ask("POST", f"/decisions/{decision['id']}/analysis").status_code == 401
    assert calls_of(database, sam) == []
    assert database.rows("select id from analysis_items where user_id = %s", [sam.id]) == []


# Invalid answers and failures


def test_an_invalid_answer_is_retried_once_and_both_calls_count(database, person, ai):
    sam = person()
    decision = add_decision(sam)
    ai.replies += [invalid, valid()]
    assert texts(changed(sam, "POST", f"/{decision['id']}/analysis"), "Flat") == words("first")
    assert [call["cost_usd"] for call in calls_of(database, sam)] == [COST, COST]


def test_two_invalid_answers_give_an_error_and_save_nothing(database, person, ai, caplog):
    caplog.set_level(logging.DEBUG)
    sam = person()
    decision = add_decision(sam)
    for call, broken in (("analysis", valid("x" * 1001)), ("criteria/suggestions", suggested("cost"))):
        ai.replies += [broken, broken]
        assert_problem(sam.ask("POST", f"/decisions/{decision['id']}/{call}"), 502)
        assert ai.replies == []
    assert changed(sam, "GET", f"/{decision['id']}") == decision
    assert len(calls_of(database, sam)) == 4
    for text in (SECRET, "x" * 1001, fake_ai.TOKEN):
        assert text not in caplog.text


@pytest.mark.parametrize(
    ("reply", "costs"),
    [(Reply(429, SECRET.encode()), False), (Reply(500, SECRET.encode()), True), (None, True)],
    ids=["refuses", "breaks down", "hangs up"],
)
def test_a_failure_is_not_retried_and_keeps_its_row(database, person, ai, caplog, reply, costs):
    caplog.set_level(logging.DEBUG)
    sam = person()
    decision = add_decision(sam)
    for call in ("analysis", "criteria/suggestions"):
        ai.replies.append(lambda _: reply)
        assert_problem(sam.ask("POST", f"/decisions/{decision['id']}/{call}"), 503)
    assert len(ai.requests) == 2
    assert changed(sam, "GET", f"/{decision['id']}") == decision
    rows = calls_of(database, sam)
    assert [(row["cost_usd"] > 0, row["input_tokens"]) for row in rows] == [(costs, None)] * 2
    assert all(row["duration_ms"] is not None for row in rows)
    assert SECRET not in caplog.text
    assert fake_ai.TOKEN not in caplog.text


def test_a_timeout_is_not_retried_and_keeps_the_highest_cost(database, person, ai, monkeypatch):
    feature = adapter.FEATURES["decision-analysis"]
    monkeypatch.setitem(adapter.FEATURES, "decision-analysis", feature._replace(timeout=0.3))
    sam = person()
    decision = add_decision(sam)
    ai.replies.append(ai.never)
    assert_problem(sam.ask("POST", f"/decisions/{decision['id']}/analysis"), 503)
    assert len(ai.requests) == 1
    [call] = calls_of(database, sam)
    assert call["cost_usd"] > feature.most_output_tokens * Decimal("0.000015")
    assert call["duration_ms"] >= 300


def test_without_settings_ai_is_unavailable_and_no_call_is_counted(database, person, ai, monkeypatch):
    monkeypatch.delenv("NEON_AI_GATEWAY_TOKEN")
    sam = person()
    decision = add_decision(sam)
    for call in ("analysis", "criteria/suggestions"):
        assert_problem(sam.ask("POST", f"/decisions/{decision['id']}/{call}"), 503)
    assert calls_of(database, sam) == []


def test_fewer_than_two_options_are_refused_before_a_call_is_counted(database, person, ai):
    sam = person()
    decision = changed(sam, "POST", "", title="Bare", objective="Be happy")
    assert "2 Options" in assert_problem(sam.ask("POST", f"/decisions/{decision['id']}/analysis"), 422)
    assert calls_of(database, sam) == []


def test_with_20_criteria_suggestions_are_refused_before_a_call_is_counted(database, person, ai):
    sam = person()
    path = f"/{add_decision(sam)['id']}/criteria"  # It has two already.
    for n in range(17):
        changed(sam, "POST", path, name=f"Criterion {n}")
    ai.replies.append(suggested("Light"))
    assert sam.ask("POST", f"/decisions{path}/suggestions").status_code == 200
    changed(sam, "POST", path, name="The last")
    message = assert_problem(sam.ask("POST", f"/decisions{path}/suggestions"), 422)
    assert "20 Criteria" in message
    assert len(ai.requests) == len(calls_of(database, sam)) == 1


# Limits


def test_two_calls_at_once_cannot_both_be_the_30th(database, person, ai, monkeypatch):
    sam = person()
    path = f"/decisions/{add_decision(sam)['id']}/criteria/suggestions"
    record_calls(database, sam, 29)
    ai.replies += [suggested("Light")] * 2
    both_have_checked = Barrier(2)
    read = store.ai_used_since

    def read_and_wait_for_the_other(*args):
        used = read(*args)
        # Calls that are counted one after the other never meet here, and then the wait ends by itself.
        with suppress(BrokenBarrierError):
            both_have_checked.wait(timeout=1)
        return used

    monkeypatch.setattr(store, "ai_used_since", read_and_wait_for_the_other)
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lambda _: sam.ask("POST", path).status_code, range(2)))
    assert sorted(answers) == [200, 429]
    assert len(ai.requests) == 1
    assert len(calls_of(database, sam)) == 30


def test_a_running_call_counts_with_its_highest_cost(database, person, ai):
    sam = person()
    path = f"/decisions/{add_decision(sam)['id']}"
    record_calls(database, sam, 1, "2.90")
    during = []

    def ask_again_and_answer(request: Request) -> Reply:
        during.append(sam.ask("POST", f"{path}/criteria/suggestions"))
        return generated(analysis(request))

    ai.replies += [ask_again_and_answer, suggested("Light")]
    assert sam.ask("POST", f"{path}/analysis").status_code == 200
    [refused] = during
    assert "still running" in assert_problem(refused, 429)
    assert 0 < int(refused.headers["retry-after"]) <= 120
    # The analysis cost less than was set aside, so there is room again.
    assert sam.ask("POST", f"{path}/criteria/suggestions").status_code == 200


def test_a_call_that_never_ended_counts_as_used_once_it_is_too_old_to_be_running(database, person, ai):
    sam = person()
    path = f"/decisions/{add_decision(sam)['id']}/criteria/suggestions"
    record_calls(database, sam, 1, "3")
    age = "update ai_calls set duration_ms = null, created_at = now() - %s where user_id = %s"
    database.rows(age, [timedelta(seconds=50), sam.id])
    assert "still running" in assert_problem(sam.ask("POST", path), 429)
    database.rows(age, [timedelta(seconds=70), sam.id])
    assert "$3" in assert_problem(sam.ask("POST", path), 429)
    assert ai.requests == []


def test_there_is_no_retry_once_the_limit_is_reached(database, person, ai):
    sam = person()
    decision = add_decision(sam)
    record_calls(database, sam, 29)
    ai.replies += [invalid, valid()]
    response = sam.ask("POST", f"/decisions/{decision['id']}/analysis")
    assert "30 AI calls" in assert_problem(response, 429)
    assert len(ai.requests) == 1
    assert changed(sam, "GET", f"/{decision['id']}") == decision


def test_a_refusal_says_when_ai_is_available_again_and_counts_no_call(database, person, ai):
    sam = person()
    path = f"/decisions/{add_decision(sam)['id']}/analysis"
    record_calls(database, sam, 30)
    response = sam.ask("POST", path)
    assert "(Europe/Berlin)" in assert_problem(response, 429)
    assert 0 < int(response.headers["retry-after"]) <= 25 * 60 * 60
    assert len(calls_of(database, sam)) == 30
    assert ai.requests == []


def test_without_a_time_zone_the_day_is_the_one_in_utc(database, person, ai):
    sam = person()
    path = f"/decisions/{add_decision(sam)['id']}/analysis"
    database.rows("update profiles set time_zone = null where user_id = %s", [sam.id])
    record_calls(database, sam, 30)
    assert "00:00 (UTC)" in assert_problem(sam.ask("POST", path), 429)


# Whose calls they are


@pytest.mark.usefixtures("each_guard")
def test_the_calls_of_another_user_do_not_count_and_their_decisions_are_not_found(database, person, ai):
    sam, alex = person(), person()
    theirs, mine = add_decision(alex), add_decision(sam)
    record_calls(database, alex, 30, "1")
    for call in ("analysis", "criteria/suggestions"):
        assert sam.ask("POST", f"/decisions/{theirs['id']}/{call}").status_code == 404
    assert ai.requests == []
    ai.replies.append(valid())
    changed(sam, "POST", f"/{mine['id']}/analysis")
    assert changed(alex, "GET", f"/{theirs['id']}") == theirs


def test_the_calls_of_another_user_are_hidden_and_refused_by_the_database(database, person):
    sam, alex = person(), person()
    for each in (sam, alex):
        record_calls(database, each, 1)
    everyone = "select distinct user_id from ai_calls"
    assert {row["user_id"] for row in database.rows(everyone)} >= {sam.id, alex.id}
    assert database.rows_as_api(everyone, sam.id) == [{"user_id": sam.id}]
    assert database.rows_as_api(everyone, None) == []
    planted = (
        "insert into ai_calls (user_id, feature, model, cost_usd)"
        f" values ('{alex.id}', 'decision-analysis', 'gemini-4-neon', 3) returning id"
    )
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        database.rows_as_api(planted, sam.id)


def test_calls_of_earlier_days_count_for_the_month_only(database, person, ai):
    sam = person(time_zone="UTC")
    path = f"/decisions/{add_decision(sam)['id']}/criteria/suggestions"
    record_calls(database, sam, 30, "0.05")
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    first = midnight.replace(day=1)
    before = midnight - timedelta(minutes=1)
    database.rows("update ai_calls set created_at = %s where user_id = %s", [before, sam.id])
    ai.replies.append(suggested("Light"))
    assert sam.ask("POST", path).status_code == 200
    record_calls(database, sam, 1, "3" if before < first else "1.5")
    assert "$3" in assert_problem(sam.ask("POST", path), 429)
