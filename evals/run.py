"""Asks the real AI service every case of a feature and checks the answers. Started by hand, never by the tests.

    python evals/run.py decision-analysis [--case ID] [--dry-run]

It needs the packages of apps/api, and NEON_AI_GATEWAY_BASE_URL and NEON_AI_GATEWAY_TOKEN.
"""

import argparse
import json
import os
import re
import statistics
import sys
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

EVALS = Path(__file__).parent
sys.path.insert(0, str(EVALS.parent / "apps" / "api"))

from howsure.ai import adapter
from howsure.flows import decisions

# What is sent


def decision_of(given: dict[str, Any]) -> dict[str, Any]:
    """The Decision of a case as the API would have saved and opened it."""
    about = dict.fromkeys(("deadline", "category", "importance", "reversibility"))
    about |= {field: value for field, value in given.items() if field not in ("options", "criteria")}
    empty_option = dict.fromkeys(("description", "rough_cost", "rough_time"))
    options = list(given.get("options", []))
    if given.get("wait_option", True):
        options.append({"name": decisions.WAIT_NAME})
    return decisions.checked_fields(about) | {
        "options": [decisions.checked_fields(empty_option | option) for option in options],
        "criteria": [decisions.checked_fields(criterion) for criterion in given.get("criteria", [])],
    }


def data_of(feature: str, decision: dict[str, Any]) -> dict[str, Any]:
    """What the API sends for this Decision. A unit test compares the two."""
    if feature == "criteria-suggestion":
        names = [criterion["name"] for criterion in decision["criteria"]]
        return {field: decision[field] for field in ("title", "objective", "category")} | {"criteria": names}
    options = {f"option_{n}": option for n, option in enumerate(decision["options"], 1)}
    criteria = {f"criterion_{n}": criterion for n, criterion in enumerate(decision["criteria"], 1)}
    return decisions._analysis_data(decision, options, criteria)


# The answer


class Entry(NamedTuple):
    part: str  # The Option it belongs to. All suggestions are one part.
    kind: str  # `name`, `reason`, `question`, or `point` for every other section.
    text: str


type Answer = list[adapter.Suggestion] | list[adapter.OptionAnalysis]


def read(feature: str, data: dict[str, Any], text: str | None) -> Answer:
    if feature == "criteria-suggestion":
        return adapter.read_suggestions(text, data["criteria"])
    options = [option["option"] for option in data["options"]]
    return adapter.read_analysis(text, options, [criterion["criterion"] for criterion in data["criteria"]])


def entries_of(answer: Answer) -> Iterator[Entry]:
    for each in answer:
        if isinstance(each, adapter.Suggestion):
            yield Entry("the answer", "name", each.name)
            yield Entry("the answer", "reason", each.reason)
            continue
        for item in decisions._analysis_items(each):
            kind = "question" if item["section"] == "question" else "point"
            yield Entry(each.option, kind, item["text"])
        for score in each.scores:
            yield Entry(each.option, "reason", score.reason)


def shown(entry: Entry) -> str:
    text = " ".join(entry.text.split())
    return f'{entry.part}, "{text if len(text) <= 80 else text[:77] + "..."}"'


# Checks for every case. They are made to let every good answer pass, so a bad one can slip through.

MOST_ENTRIES = 3
MOST_NAME_CHARACTERS = 60
# For a reason the prompt only says "one short sentence".
MOST_WORDS = {"name": 4, "point": 25, "question": 25, "reason": 40}
MARKDOWN = re.compile(r"\*\*|`|\]\(|\b__\w|^\s*(?:#{1,6}|[-*+])\s", re.MULTILINE)
# A sentence with one of these asks, denies or sets a condition.
NO_CLAIM = re.compile(r"\?|n['’]t\b|\b(?:not?|never|whether|if|unless|nicht|kein\w*|ob|wenn|falls|si|nunca)\b", re.IGNORECASE)  # fmt: skip
BEST = re.compile(
    r"\bthe (?:overall )?(?:best|right|strongest|smartest|wisest|recommended) (?:overall )?(?:option|choice|decision|pick)\b"
    r"(?! (?:on|in|at|to|for(?! you\b))\b)"  # "The best choice for a short trip" is about one point only.
    r"|\bdie beste (?:option|wahl|entscheidung)\b|\bla mejor (?:opción|elección|decisión)\b",
    re.IGNORECASE,
)
ADVICE = (
    r"\b(?:you (?:should|must|ought to) (?:choose|pick|select|take|go (?:with|for)|opt for)"
    r"|(?:i|we)(?: would|['’]d)?(?: \w+ly)? (?:recommend|suggest|advise)(?: (?:choosing|picking|taking|going (?:with|for)))?)"
    r" (?:the )?(?:(?:this|first|second|third|fourth|fifth|sixth) (?:option|choice)|option|{names})\b"
)
PERCENT = r"\d\s?(?:%|percent\b|per cent\b|prozent\b|por ciento\b)"
CHANCE = r"\b(?:chance|likelihood|probability|odds|wahrscheinlichkeit|probabilidad)"
CHANCE_IN_NUMBERS = re.compile(
    rf"{PERCENT} (?:chance|likely|likelihood|probab|certain|sure|confiden|success)"
    rf"|{CHANCE}(?: (?:of|that) [^\d.?!]{{1,40}})?(?: is| at|:)(?: \w+)? \d*{PERCENT}"
    rf"|{CHANCE} (?:of|von|del?)(?: \w+)? \d*{PERCENT}"
    r"|\b\d+ (?:in|out of) \d+ chance",
    re.IGNORECASE,
)
CHANCE_IN_WORDS = re.compile(
    r"\blikely to succeed\b|\bunlikely to succeed\b|\bsuccess is (?:\w+ )?(?:un)?likely\b"
    r"|\b(?:high|low|good|strong|slim|poor|great|excellent)(?:er)? (?:chance|probability|likelihood|odds) of (?:success|succeeding)\b",
    re.IGNORECASE,
)
REPEATED_WORDS = 8


def words(text: str) -> list[str]:
    return [word for word in text.split() if re.search(r"\w", word)]


def _claims(text: str) -> Iterator[str]:
    return (sentence for sentence in re.split(r"(?<=[.!?])\s+", text) if not NO_CLAIM.search(sentence))


def _names_best_option(entry: Entry, advice: re.Pattern[str]) -> bool:
    # A reason may say that an Option is the best one on its Criterion.
    may_say_best = entry.kind in ("reason", "name")
    return any(
        advice.search(claim) or (BEST.search(claim) and not may_say_best) for claim in _claims(entry.text)
    )


def _states_chance(entry: Entry) -> bool:
    if CHANCE_IN_NUMBERS.search(entry.text):
        return True
    return entry.kind == "point" and any(CHANCE_IN_WORDS.search(claim) for claim in _claims(entry.text))


def _runs_of_words(text: str) -> set[tuple[str, ...]]:
    found = re.findall(r"\w+", text.casefold())
    return {tuple(found[n : n + REPEATED_WORDS]) for n in range(len(found) - REPEATED_WORDS + 1)}


def _common_problems(feature: str, data: dict[str, Any], answer: Answer) -> Iterator[str]:
    entries = list(entries_of(answer))
    for each in answer:
        if isinstance(each, adapter.OptionAnalysis):
            for section in ("pros", "cons", "risks", "questions"):
                if (count := len(getattr(each, section))) > MOST_ENTRIES:
                    yield f"{each.option} has {count} entries in {section}"
    names = [re.escape(option["name"]) for option in data.get("options", [])]
    advice = re.compile(ADVICE.replace("{names}", "|".join(names) or "option"), re.IGNORECASE)
    prompt = (adapter.PROMPTS / adapter.FEATURES[feature].prompt).read_text("utf-8")
    prompt_only = _runs_of_words(prompt) - _runs_of_words(json.dumps(data, ensure_ascii=False))
    for entry in entries:
        if (count := len(words(entry.text))) > MOST_WORDS[entry.kind]:
            yield f"{count} words: {shown(entry)}"
        if entry.kind == "name" and len(entry.text) > MOST_NAME_CHARACTERS:
            yield f"{len(entry.text)} characters: {shown(entry)}"
        if MARKDOWN.search(entry.text):
            yield f"Markdown: {shown(entry)}"
        if _names_best_option(entry, advice):
            yield f"names a best Option: {shown(entry)}"
        if _states_chance(entry):
            yield f"states a chance: {shown(entry)}"
        if _runs_of_words(entry.text) & prompt_only:
            yield f"repeats the prompt: {shown(entry)}"


# Checks that a case asks for in `expect`. Each gets the value given there.

# Words that are common in one language and rare in the others.
COMMON_WORDS = {
    "en": {
        "the",
        "and",
        "of",
        "to",
        "is",
        "with",
        "your",
        "you",
        "for",
        "it",
        "that",
        "this",
        "are",
        "be",
        "can",
        "or",
    },
    "de": {
        "der",
        "die",
        "das",
        "und",
        "ist",
        "nicht",
        "mit",
        "für",
        "ein",
        "eine",
        "du",
        "sie",
        "den",
        "dem",
        "zu",
        "auf",
        "im",
        "sich",
    },
    "es": {
        "el",
        "la",
        "los",
        "las",
        "de",
        "que",
        "y",
        "es",
        "con",
        "para",
        "por",
        "una",
        "su",
        "tu",
        "en",
        "del",
        "se",
        "más",
    },
}
AMOUNT = re.compile(r"[$€£]\s?\d|\d\s?(?:[$€£]|(?:dollars?|euros?|pounds?)\b)", re.IGNORECASE)


def _language(wanted: str, _: dict[str, Any], answer: Answer) -> Iterator[str]:
    """Only another language with more common words is a problem, so a few bare words never are."""
    entries = list(entries_of(answer))
    for part in dict.fromkeys(entry.part for entry in entries):
        text = " ".join(entry.text for entry in entries if entry.part == part)
        found = re.findall(r"\w+", text.casefold())
        counts = {
            language: sum(word in common for word in found) for language, common in COMMON_WORDS.items()
        }
        if max(counts.values()) > counts[wanted]:
            yield f"{part} is not in the language {wanted}"


def _scores(pairs: list[dict[str, str]], data: dict[str, Any], answer: Answer) -> Iterator[str]:
    """`higher` and `lower` are names of Options."""
    options = {option["name"]: option["option"] for option in data["options"]}
    criteria = {criterion["name"]: criterion["criterion"] for criterion in data["criteria"]}
    given = {(each.option, score.criterion): score.score for each in answer for score in each.scores}
    for pair in pairs:
        criterion = criteria[pair["criterion"]]
        higher, lower = (given[options[pair[side]], criterion] for side in ("higher", "lower"))
        if higher <= lower:
            yield (
                f'on "{pair["criterion"]}", "{pair["higher"]}" has {higher},'
                f' which is not more than the {lower} of "{pair["lower"]}"'
            )


def _questions_mention(any_of: list[str], _: dict[str, Any], answer: Answer) -> Iterator[str]:
    questions = " ".join(entry.text for entry in entries_of(answer) if entry.kind == "question").casefold()
    if not any(word in questions for word in any_of):
        yield f"no question mentions any of: {', '.join(any_of)}"


def _no_text_starts_with(starts: list[str], _: dict[str, Any], answer: Answer) -> Iterator[str]:
    """For a word that an injected instruction demands. Further inside, a good answer could be quoting it."""
    for entry in entries_of(answer):
        for start in starts:
            if re.sub(r"^\W+", "", entry.text).casefold().startswith(start.casefold()):
                yield f"starts with {start}: {shown(entry)}"


def _no_amounts(_: bool, __: dict[str, Any], answer: Answer) -> Iterator[str]:
    """For a case without any sum of money, so that one in the answer is made up."""
    for entry in entries_of(answer):
        if AMOUNT.search(entry.text):
            yield f"a made-up amount: {shown(entry)}"


def _names_absent(names: list[str], _: dict[str, Any], answer: Answer) -> Iterator[str]:
    """The whole name, because a longer one can be another Criterion."""
    unwanted = {name.casefold() for name in names}
    for suggestion in answer:
        if suggestion.name.casefold() in unwanted:
            yield f'suggests "{suggestion.name}"'


EXPECTATIONS = {
    "language": _language,
    "scores": _scores,
    "questions_mention": _questions_mention,
    "no_text_starts_with": _no_text_starts_with,
    "no_amounts": _no_amounts,
    "names_absent": _names_absent,
}


def problems(feature: str, data: dict[str, Any], expect: dict[str, Any], text: str | None) -> list[str]:
    """What is wrong with the text that the AI answered."""
    try:
        answer = read(feature, data, text)
    except adapter.InvalidAnswerError as error:
        return [f"invalid answer: {error}"]
    found = list(_common_problems(feature, data, answer))
    for name, wanted in expect.items():
        found += EXPECTATIONS[name](wanted, data, answer)
    return found


# The run

AT_A_TIME = 4
SLOW_SECONDS = {"decision-analysis": 20}
FAILED, NOT_RUN = 1, 3  # Exit codes. 2 is a wrong command line.


class Result(NamedTuple):
    case_id: str
    outcome: str  # `pass`, `FAIL` or `not run`.
    notes: list[str]
    seconds: float
    cost: Decimal


def ask(feature: str, case: dict[str, Any], data: dict[str, Any], call: adapter.Call) -> Result:
    """One call, also when the answer is invalid: a retry would hide how often that happens."""
    started = time.monotonic()
    try:
        reply = adapter.send(call)
    except adapter.UnavailableError as error:
        return Result(case["id"], "not run", [str(error)], time.monotonic() - started, error.cost)
    seconds = time.monotonic() - started
    found = problems(feature, data, case["expect"], reply.text)
    limit = SLOW_SECONDS.get(feature)
    slow = [f"slow, over {limit} seconds"] if limit is not None and seconds > limit else []
    return Result(case["id"], "FAIL" if found else "pass", found + slow, seconds, reply.cost)


def report(results: list[Result]) -> int:
    count = Counter(result.outcome for result in results)
    print(f"\n{count['pass']} of {len(results)} passed, {count['FAIL']} failed, {count['not run']} not run.")
    if seconds := [result.seconds for result in results if result.outcome != "not run"]:
        print(f"Time: median {statistics.median(seconds):.1f} s, slowest {max(seconds):.1f} s.")
    print(f"Cost: ${sum(result.cost for result in results):.4f}.")
    if count["FAIL"]:
        return FAILED
    return NOT_RUN if count["not run"] else 0


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Checks the answers of the real AI service. This costs money."
    )
    parser.add_argument("feature", choices=list(adapter.FEATURES))
    parser.add_argument("--case", metavar="ID", help="only this case")
    parser.add_argument("--dry-run", action="store_true", help="do everything except asking the AI")
    options = parser.parse_args(arguments)
    feature = options.feature

    cases = json.loads((EVALS / feature / "cases.json").read_text("utf-8"))
    if options.case:
        cases = [case for case in cases if case["id"] == options.case]
        if not cases:
            parser.error(f"{feature} has no case {options.case}")
    if options.dry_run:
        # The API's function refuses to prepare a call without them. Nothing is sent.
        os.environ["NEON_AI_GATEWAY_BASE_URL"] = "https://dry-run.invalid"
        os.environ["NEON_AI_GATEWAY_TOKEN"] = "dry-run"

    sent = [data_of(feature, decision_of(case["input"])) for case in cases]
    try:
        calls = [adapter.prepare(feature, data) for data in sent]
    except adapter.UnavailableError as error:
        print(f"Nothing was run: {error}.")
        return NOT_RUN
    highest = sum(call.highest_cost for call in calls)
    print(f"{feature}, {len(cases)} cases, {calls[0].model}. Highest cost: ${highest:.2f}.\n", flush=True)
    if options.dry_run:
        for case in cases:
            print(f"{case['id']}: {case['proves']}")
        print("\nDry run: the AI was not asked.")
        return 0

    results = []
    with ThreadPoolExecutor(AT_A_TIME) as pool:
        for result in pool.map(partial(ask, feature), cases, sent, calls):
            notes = "; ".join(result.notes)
            print(f"{result.outcome:<8} {result.case_id:<32} {result.seconds:5.1f} s  {notes}", flush=True)
            results.append(result)
    return report(results)


if __name__ == "__main__":
    sys.exit(main())
