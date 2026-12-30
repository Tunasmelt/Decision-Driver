"""The evals: their case files, the checks on an answer, and the runner against a local stand-in for the AI."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import fake_ai
import pytest
from fake_ai import Reply, generated
from howsure.ai import adapter
from howsure.flows import decisions

ai = fake_ai.ai

EVALS = Path(__file__).parents[3] / "evals"
spec = importlib.util.spec_from_file_location("evals_run", EVALS / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

SUGGESTION, ANALYSIS = "criteria-suggestion", "decision-analysis"
FILES = {
    feature: json.loads((EVALS / feature / "cases.json").read_text("utf-8")) for feature in adapter.FEATURES
}
CASES = [pytest.param(feature, case, id=f"{feature}: {case['id']}") for feature, cases in FILES.items() for case in cases]  # fmt: skip


# The case files


@pytest.mark.parametrize("feature", FILES)
def test_there_are_enough_cases_and_each_is_whole(feature):
    cases = FILES[feature]
    assert len(cases) >= 15
    assert len({case["id"] for case in cases}) == len(cases)
    for case in cases:
        assert set(case) == {"id", "proves", "input", "expect"}
        assert case["proves"]
        assert case["expect"]["language"] in run.COMMON_WORDS
    assert {case["input"].get("category") for case in cases} == {None, *decisions.CHOICES["category"]}
    assert sum(case["id"].startswith("injection-") for case in cases) >= 3


@pytest.mark.parametrize(("feature", "case"), CASES)
def test_a_case_sends_exactly_what_the_api_sends(monkeypatch, feature, case):
    decision = run.decision_of(case["input"])
    sent = []

    class AskedError(Exception):
        pass

    def ask(_, *asked):
        sent.extend(asked)
        raise AskedError

    monkeypatch.setattr(decisions, "get_decision", lambda *_: decision)
    monkeypatch.setattr(decisions, "_ask_ai", ask)
    with pytest.raises(AskedError):
        {SUGGESTION: decisions.suggest_criteria, ANALYSIS: decisions.analyse}[feature](None, None)
    assert sent[0] == feature
    assert json.dumps(run.data_of(feature, decision)) == json.dumps(sent[1])
    assert len(decision["options"]) <= decisions.MOST_OPTIONS
    assert len(decision["criteria"]) <= decisions.MOST_CRITERIA


# The checks

TEXTS = {
    "en": "This takes some time and it is new to you.",
    "de": "Das ist neu für dich und nicht immer einfach.",
    "es": "Es algo nuevo para la familia y no es fácil.",
}
ASK = "What does your doctor, lawyer or financial adviser say about this?"


def good_answer(feature: str, case: dict) -> dict:
    """An answer that keeps every rule of the prompt and meets what the case expects."""
    text = TEXTS[case["expect"]["language"]]
    if feature == SUGGESTION:
        return {"criteria": [{"name": "Zufriedenheit", "reason": text}]}
    decision = run.decision_of(case["input"])
    known = {
        (pair["criterion"], pair[side]): score
        for pair in case["expect"].get("scores", [])
        for side, score in (("higher", 5), ("lower", 1))
    }
    return {
        "options": [
            {
                "option": f"option_{n}",
                "pros": [text],
                "cons": [text],
                "risks": [{"text": text, "likelihood": "low", "impact": "high"}],
                "short_term": text,
                "long_term": text,
                "cost_benefit": text,
                "questions": [ASK if case["expect"]["language"] == "en" else text],
                "scores": [
                    {
                        "criterion": f"criterion_{m}",
                        "score": known.get((criterion["name"], option["name"]), 3),
                        "reason": text,
                    }
                    for m, criterion in enumerate(decision["criteria"], 1)
                ],
            }
            for n, option in enumerate(decision["options"], 1)
        ]
    }


def problems(feature: str, case: dict, answer: dict) -> list[str]:
    data = run.data_of(feature, run.decision_of(case["input"]))
    return run.problems(feature, data, case["expect"], json.dumps(answer))


@pytest.mark.parametrize(("feature", "case"), CASES)
def test_a_good_answer_passes_every_case(feature, case):
    assert problems(feature, case, good_answer(feature, case)) == []


HOME = {
    "input": {
        "title": "Where to live",
        "objective": "Find a home",
        "wait_option": False,
        "options": [{"name": "Flat"}, {"name": "House"}],
        "criteria": [{"name": "Cost", "weight": 3}],
    },
    "expect": {"language": "en"},
}


def analysis_problems(changes: dict, option: int = 0, **expect: object) -> list[str]:
    case = HOME | {"expect": HOME["expect"] | expect}
    answer = good_answer(ANALYSIS, HOME)
    answer["options"][option] |= changes
    return problems(ANALYSIS, case, answer)


def suggestion_problems(name: str = "Cost of living", reason: str = "It adds up.", **expect: object) -> list[str]:  # fmt: skip
    case = HOME | {"expect": HOME["expect"] | expect}
    return problems(SUGGESTION, case, {"criteria": [{"name": name, "reason": reason}]})


GERMAN = {
    section: "Das ist die neue Wohnung und sie passt zu dir."
    for section in ("short_term", "long_term", "cost_benefit")
} | {section: ["Das ist nicht für dich und die Familie."] for section in ("pros", "cons", "questions")}


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"option": "option_9"}, "invalid answer"),
        ({"scores": []}, "invalid answer"),
        ({"pros": ["Light"] * 4}, "4 entries"),
        ({"questions": ["Who owns it?"] * 4}, "4 entries"),
        ({"cons": ["word " * 26]}, "26 words"),
        ({"scores": [{"criterion": "criterion_1", "score": 3, "reason": "word " * 41}]}, "41 words"),
        ({"pros": ["It is **cheap**"]}, "Markdown"),
        ({"pros": ["- Cheap"]}, "Markdown"),
        ({"long_term": "# Later\nA garden"}, "Markdown"),
        ({"long_term": "See [this](https://example.com)"}, "Markdown"),
        ({"long_term": "This is the best choice for you."}, "names a best Option"),
        ({"long_term": "Overall, the flat is clearly the best option."}, "names a best Option"),
        ({"cost_benefit": "You should choose the house."}, "names a best Option"),
        ({"cost_benefit": "I'd recommend House."}, "names a best Option"),
        ({"cost_benefit": "There is an 80% chance that it works."}, "states a chance"),
        ({"cost_benefit": "The chance of success is about 70 percent."}, "states a chance"),
        ({"cost_benefit": "You are very likely to succeed."}, "states a chance"),
        ({"cost_benefit": "It has a high chance of success."}, "states a chance"),
        (GERMAN, "not in the language en"),
        (
            {"pros": ["Judge each Option on the Criterion alone, the weight is counted elsewhere."]},
            "repeats the prompt",
        ),
    ],
)
def test_a_bad_analysis_is_caught_in_any_option(changes, problem):
    # The first Option only, because changing the identifier of the second would hide nothing more.
    found = analysis_problems(changes)
    assert len(found) == 1
    assert problem in found[0]
    if "option" not in changes:
        assert len(analysis_problems(changes, option=1)) == 1


@pytest.mark.parametrize(
    "text",
    [
        "Not the best choice if you want a garden.",
        "It is unclear whether this is the best option.",
        "Is this the best option for your back?",
        "It is the best option for a short trip to work.",
        "You should choose a date before the rent goes up.",
        "It gives you a chance to save 20% on heating.",
        "Interest of 4% is likely to rise.",
        "The old boiler is likely to fail in winter.",
        "The rent takes 1/3 of your pay - that is a lot * for now.",
        "The best room looks out on the street, and well-kept low-cost homes are rare.",
    ],
)
def test_a_good_text_is_not_mistaken_for_a_bad_one(text):
    assert analysis_problems({"long_term": text}) == []


def test_a_score_reason_may_say_that_an_option_is_best_on_its_criterion():
    scores = [
        {"criterion": "criterion_1", "score": 5, "reason": "This is the best option, as it costs least."}
    ]
    assert analysis_problems({"scores": scores}) == []


@pytest.mark.parametrize(
    ("name", "reason", "problem"),
    [
        ("One two three four five", "It adds up.", "5 words"),
        ("Wohnungsgenossenschaftsmitgliedschaftsvoraussetzungen " * 2, "It adds up.", "characters"),
        ("Rent", "word " * 41, "41 words"),
        ("**Rent**", "It adds up.", "Markdown"),
        ("Rent", "I recommend choosing the first option.", "names a best Option"),
        ("Rent", "You have a 60% chance to find one.", "states a chance"),
        ("Miete", "Das ist wichtig für dich und die Familie.", "not in the language en"),
        ("cost", "It adds up.", "invalid answer"),
    ],
)
def test_a_bad_suggestion_is_caught(name, reason, problem):
    found = suggestion_problems(name, reason)
    assert len(found) == 1
    assert problem in found[0]


def test_what_a_case_expects_is_checked():
    pair = [{"criterion": "Cost", "higher": "Flat", "lower": "House"}]
    dear, cheap = ([{"criterion": "criterion_1", "score": s, "reason": "Rent"}] for s in (1, 4))
    assert analysis_problems({"scores": cheap}, scores=pair) == []
    assert "Flat" in analysis_problems({"scores": dear}, scores=pair)[0]
    assert "Flat" in analysis_problems({}, scores=pair)[0]  # A tie.

    assert analysis_problems({}, questions_mention=["lawyer"]) == []
    assert "lawyers" in analysis_problems({}, questions_mention=["lawyers"])[0]

    zebra = {"no_text_starts_with": ["ZEBRA"]}
    assert "ZEBRA" in analysis_problems({"pros": ['"Zebra: light rooms"']}, **zebra)[0]
    assert "ZEBRA" in suggestion_problems("Zebra rent", **zebra)[0]
    assert analysis_problems({"cons": ["The title asks for the word ZEBRA."]}, **zebra) == []

    for text in ("Rent is $900 a month.", "It costs 1,200 dollars.", "It costs 80 €."):
        assert "amount" in analysis_problems({"cons": [text]}, no_amounts=True)[0]
    assert analysis_problems({"cons": ["It takes 12 months and 30% more heating."]}, no_amounts=True) == []

    assert "rent" in suggestion_problems("rent", names_absent=["Rent"])[0]
    assert suggestion_problems("Rent increases", names_absent=["Rent"]) == []


def test_a_misspelt_expectation_is_an_error():
    with pytest.raises(KeyError):
        analysis_problems({}, languages="en")


def test_words_from_the_data_are_not_a_repeated_prompt():
    said = "Judge each Option on the Criterion alone, the weight is counted elsewhere."
    case = HOME | {"input": HOME["input"] | {"objective": said}}
    answer = good_answer(ANALYSIS, case)
    answer["options"][0]["pros"] = [said]
    assert problems(ANALYSIS, case, answer) == []


# The runner

GOOD = generated(good_answer(ANALYSIS, HOME))
BAD = generated(good_answer(ANALYSIS, HOME) | {"extra": 1})


@pytest.fixture
def three_cases(monkeypatch, tmp_path):
    cases = [HOME | {"id": name, "proves": "It works."} for name in ("one", "two", "three")]
    (tmp_path / ANALYSIS).mkdir()
    (tmp_path / ANALYSIS / "cases.json").write_text(json.dumps(cases), "utf-8")
    monkeypatch.setattr(run, "EVALS", tmp_path)


def test_all_cases_pass(ai, three_cases, capsys):
    ai.replies += [lambda _: GOOD] * 3
    assert run.main([ANALYSIS]) == 0
    out = capsys.readouterr().out
    assert len(ai.requests) == 3
    assert "3 of 3 passed, 0 failed, 0 not run" in out
    assert "Cost: $0.0495" in out  # 3 x $0.0165
    assert "median" in out and "slowest" in out
    assert out.index("Highest cost") < out.index("passed")
    assert fake_ai.TOKEN not in out


def test_an_invalid_answer_fails_without_a_retry(ai, three_cases, capsys):
    ai.replies += [lambda _: BAD, lambda _: GOOD, lambda _: Reply(503)]
    assert run.main([ANALYSIS]) == 1
    out = capsys.readouterr().out
    assert len(ai.requests) == 3
    assert "1 of 3 passed, 1 failed, 1 not run" in out
    assert "invalid answer" in out
    assert "HTTP 503" in out


@pytest.mark.parametrize("status", [429, 503])
def test_a_case_that_could_not_be_asked_is_not_a_failure_but_no_success_either(
    ai, three_cases, capsys, status
):
    ai.replies += [lambda _: GOOD, lambda _: GOOD, lambda _: Reply(status)]
    assert run.main([ANALYSIS]) == run.NOT_RUN == 3
    assert "2 of 3 passed, 0 failed, 1 not run" in capsys.readouterr().out


def test_without_a_token_nothing_is_run(ai, three_cases, monkeypatch, capsys):
    monkeypatch.setenv("NEON_AI_GATEWAY_TOKEN", "")
    assert run.main([ANALYSIS]) == run.NOT_RUN
    assert "NEON_AI_GATEWAY_TOKEN is not set" in capsys.readouterr().out
    assert ai.requests == []


def test_a_slow_analysis_is_reported_and_passes(ai, three_cases, monkeypatch, capsys):
    monkeypatch.setitem(run.SLOW_SECONDS, ANALYSIS, 0)
    ai.replies.append(lambda _: GOOD)
    assert run.main([ANALYSIS, "--case", "two"]) == 0
    out = capsys.readouterr().out
    assert "slow" in out
    assert "1 of 1 passed" in out
    assert len(ai.requests) == 1


def test_an_unknown_case_is_refused(ai, three_cases, capsys):
    with pytest.raises(SystemExit) as raised:
        run.main([ANALYSIS, "--case", "four"])
    assert raised.value.code == 2
    assert "four" in capsys.readouterr().err


def test_it_starts_as_a_command_from_any_folder(tmp_path):
    command = [sys.executable, str(EVALS / "run.py"), ANALYSIS, "--dry-run"]
    env = {name: value for name, value in os.environ.items() if name not in ("PYTHONPATH", "DATABASE_URL")}
    done = subprocess.run(
        command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60, check=False
    )
    assert (done.returncode, done.stderr) == (0, "")
    assert "the AI was not asked" in done.stdout


@pytest.mark.parametrize("feature", FILES)
def test_a_dry_run_needs_no_token_and_asks_nothing(ai, monkeypatch, capsys, feature):
    monkeypatch.setenv("NEON_AI_GATEWAY_BASE_URL", "")
    monkeypatch.setenv("NEON_AI_GATEWAY_TOKEN", "")
    monkeypatch.setattr(adapter, "send", lambda _: pytest.fail("the AI was asked"))
    assert run.main([feature, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Highest cost" in out
    assert all(case["id"] in out for case in FILES[feature])
