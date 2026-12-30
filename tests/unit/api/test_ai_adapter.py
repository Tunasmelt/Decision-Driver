"""The call to the AI service against a local stand-in, and the check of its answers."""

import json
import socket
import threading
import time
from contextlib import ExitStack, suppress
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

import fake_ai
import pytest
from fake_ai import Reply, generated
from howsure.ai import adapter
from howsure.ai.adapter import InvalidAnswerError, UnavailableError

ai = fake_ai.ai

PROMPTS = Path(__file__).parents[3] / "prompts"
DATA = {"title": "Où habiter? 家", "objective": "Find a home"}
OPTIONS, CRITERIA = ["option_1", "option_2"], ["criterion_1", "criterion_2"]


def analysis() -> dict:
    return {
        "options": [
            {
                "option": option,
                "pros": ["Near work"],
                "cons": ["Loud"],
                "risks": [{"text": "The roof leaks", "likelihood": "low", "impact": "high"}],
                "short_term": "Moving",
                "long_term": "A garden",
                "cost_benefit": "Worth it",
                "questions": ["Who owns it?"],
                "scores": [{"criterion": c, "score": 4, "reason": "Rents are low"} for c in CRITERIA],
            }
            for option in OPTIONS
        ]
    }


def suggestions(*names: str) -> dict:
    return {"criteria": [{"name": name, "reason": "It matters"} for name in names]}


# The request


@pytest.mark.parametrize(
    ("feature", "model"),
    [("criteria-suggestion", "gemini-3-5-flash-lite"), ("decision-analysis", "gemini-4-neon")],
)
def test_the_request_holds_the_prompt_the_data_and_nothing_else(ai, feature, model):
    ai.replies.append(lambda _: generated("{}"))
    adapter.send(adapter.prepare(feature, DATA))

    [request] = ai.requests
    assert request.path == f"/gemini/v1beta/models/{model}:generateContent"
    assert request.headers["authorization"] == f"Bearer {fake_ai.TOKEN}"
    assert request.headers["content-type"] == "application/json"
    assert request.data == DATA
    assert set(request.body) == {"systemInstruction", "contents", "generationConfig"}
    prompt = (PROMPTS / feature / "v1.md").read_text("utf-8")
    assert request.body["systemInstruction"] == {"parts": [{"text": prompt}]}
    config = request.body["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["responseSchema"]["type"] == "OBJECT"
    assert config["maxOutputTokens"] > 0
    assert ("thinkingConfig" in config) == (model == "gemini-4-neon")


def test_a_setting_chooses_another_model_whose_price_is_known(ai, monkeypatch):
    monkeypatch.setenv("AI_DECISION_MODEL", "gemini-3-5-flash-lite")
    ai.replies.append(lambda _: generated("{}"))
    call = adapter.prepare("decision-analysis", DATA)
    assert call.model == "gemini-3-5-flash-lite"
    assert adapter.send(call).cost == Decimal("0.00265")  # 500 x $0.30 and 1,000 x $2.50 per million
    assert "thinkingConfig" not in ai.requests[0].body["generationConfig"]


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("NEON_AI_GATEWAY_BASE_URL", ""),
        ("NEON_AI_GATEWAY_TOKEN", ""),
        ("AI_DECISION_MODEL", "gemini-unknown"),
    ],
)
def test_without_a_usable_setting_ai_is_unavailable(ai, monkeypatch, setting, value):
    monkeypatch.setenv(setting, value)
    with pytest.raises(UnavailableError, match=setting):
        adapter.prepare("decision-analysis", DATA)


def test_a_call_does_not_show_its_token_or_its_texts(ai):
    shown = repr(adapter.prepare("decision-analysis", DATA))
    assert fake_ai.TOKEN not in shown
    assert "Find a home" not in shown


# The reply


def test_the_reply_is_the_text_without_thoughts_and_the_cost_with_them(ai):
    ai.replies.append(lambda _: generated('{"a": "long enough"}'))
    call = adapter.prepare("decision-analysis", DATA)
    reply = adapter.send(call)
    # 500 x $3 and 1,000 x $15 per million
    assert reply == ('{"a": "long enough"}', 500, 1000, Decimal("0.0165"))
    assert call.highest_cost > reply.cost


def test_the_highest_cost_grows_with_the_data_and_covers_the_whole_answer(ai):
    small, large = (adapter.prepare("decision-analysis", {"title": "家" * n}) for n in (1, 1001))
    assert large.highest_cost - small.highest_cost == 3000 * Decimal("0.000003")  # 3 bytes each
    most_output = adapter.FEATURES["decision-analysis"].most_output_tokens
    assert small.highest_cost > most_output * Decimal("0.000015")


@pytest.mark.parametrize(
    "reply",
    [
        generated("{}", finish="MAX_TOKENS"),
        generated("{}", finish="SAFETY"),
        generated(""),
        Reply(body=json.dumps({"promptFeedback": {"blockReason": "OTHER"}, "usageMetadata": fake_ai.USAGE}).encode()),
    ],
    ids=["cut off", "stopped", "empty", "blocked"],
)  # fmt: skip
def test_a_reply_without_a_whole_text_has_a_cost_but_no_text(ai, reply):
    ai.replies.append(lambda _: reply)
    assert adapter.send(adapter.prepare("decision-analysis", DATA)) == (None, 500, 1000, Decimal("0.0165"))


@pytest.mark.parametrize(
    "reply",
    [
        generated("{}", usage=None),
        generated("{}", usage={"promptTokenCount": -1}),
        generated("{}", usage={"candidatesTokenCount": 5}),
        Reply(body=b"<html>"),
        Reply(body=b"[]"),
    ],
    ids=["no usage", "impossible usage", "half of the usage", "not JSON", "not an object"],
)
def test_without_usage_the_cost_stays_the_highest(ai, reply):
    ai.replies.append(lambda _: reply)
    call = adapter.prepare("decision-analysis", DATA)
    assert adapter.send(call)[1:] == (None, None, call.highest_cost)


# Failures


@pytest.mark.parametrize("status", [400, 401, 403, 413, 429, 503, 500, 502, 302])
def test_an_error_means_ai_is_unavailable_and_costs_nothing_only_when_surely_no_work_was_done(ai, status):
    ai.replies.append(lambda _: Reply(status, b'{"error": {"message": "Find a home"}}'))
    call = adapter.prepare("decision-analysis", DATA)
    with pytest.raises(UnavailableError) as raised:
        adapter.send(call)
    assert str(raised.value) == f"HTTP {status}"
    assert raised.value.cost == (call.highest_cost if status in (500, 502, 302) else 0)


def test_a_service_that_is_not_there_costs_nothing(ai, monkeypatch):
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        monkeypatch.setenv("NEON_AI_GATEWAY_BASE_URL", f"http://127.0.0.1:{free.getsockname()[1]}")
        with pytest.raises(UnavailableError) as raised:
            adapter.send(adapter.prepare("decision-analysis", DATA))
    assert (str(raised.value), raised.value.cost) == ("ConnectError", 0)


@pytest.mark.parametrize("address", ["no-scheme", "http://[broken"])
def test_a_wrong_address_costs_nothing(ai, monkeypatch, address):
    monkeypatch.setenv("NEON_AI_GATEWAY_BASE_URL", address)
    with pytest.raises(UnavailableError) as raised:
        adapter.send(adapter.prepare("decision-analysis", DATA))
    assert raised.value.cost == 0


@pytest.mark.parametrize("how", ["silence", "a trickle", "hanging up"])
def test_a_reply_that_does_not_come_in_time_keeps_the_highest_cost(ai, monkeypatch, how):
    feature = adapter.FEATURES["decision-analysis"]
    monkeypatch.setitem(adapter.FEATURES, "decision-analysis", feature._replace(timeout=0.3))
    trickle = Reply(body=b"x" * 200, slowly=True)
    ai.replies.append({"silence": ai.never, "a trickle": lambda _: trickle}.get(how, lambda _: None))
    call = adapter.prepare("decision-analysis", DATA)
    started = time.monotonic()
    with pytest.raises(UnavailableError) as raised:
        adapter.send(call)
    assert time.monotonic() - started < 2
    assert raised.value.cost == call.highest_cost


LIMIT = 0.5
HEAD = b"HTTP/1.1 200 OK\r\ncontent-length: 1000\r\n\r\n"
# What the service sends, each followed by a pause of 0.1 seconds. After the last one it is silent.
SLOW = {
    "trickling headers": [b"HTTP/1.1 200 OK\r\n", *[b"x-more: 1\r\n"] * 50],
    "a first part and then silence": [HEAD + b"{"],
    "a steady trickle": [HEAD, *[b"x"] * 50],
    "silence": [],
}


def slow_service(listener: socket.socket, parts: list[bytes], closed: threading.Event) -> None:
    connection, _ = listener.accept()
    with connection, suppress(ConnectionError):
        connection.settimeout(0.1)
        for part in [*parts, *[b""] * 50]:
            connection.sendall(part)
            with suppress(TimeoutError):
                while connection.recv(65536):
                    pass
                break
        else:
            return
    closed.set()


def time_until_unavailable(monkeypatch, address: str) -> tuple[float, Decimal, Decimal]:
    """Seconds, the cost and the highest cost."""
    feature = adapter.FEATURES["decision-analysis"]
    monkeypatch.setitem(adapter.FEATURES, "decision-analysis", feature._replace(timeout=LIMIT))
    monkeypatch.setenv("NEON_AI_GATEWAY_BASE_URL", address)
    call = adapter.prepare("decision-analysis", DATA)
    before = set(threading.enumerate())
    started = time.monotonic()
    with pytest.raises(UnavailableError) as raised:
        adapter.send(call)
    seconds = time.monotonic() - started
    assert set(threading.enumerate()) <= before, "a thread stayed behind"
    return seconds, raised.value.cost, call.highest_cost


@pytest.mark.parametrize("how", SLOW)
def test_a_slow_answer_ends_at_the_limit_and_closes_the_connection(ai, monkeypatch, how):
    closed = threading.Event()
    with socket.create_server(("127.0.0.1", 0)) as listener:
        service = threading.Thread(target=slow_service, args=[listener, SLOW[how], closed])
        service.start()
        address = f"http://127.0.0.1:{listener.getsockname()[1]}"
        seconds, cost, highest_cost = time_until_unavailable(monkeypatch, address)
        assert closed.wait(1), "the connection stayed open"
        service.join()
    assert LIMIT <= seconds < LIMIT + 1
    assert cost == highest_cost


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_a_slow_connection_ends_at_the_limit_and_costs_nothing(ai, monkeypatch, scheme):
    """With http nobody accepts the connection. With https it is there, but the handshake gets no answer."""
    with socket.create_server(("127.0.0.1", 0), backlog=0) as listener, ExitStack() as waiting:
        if scheme == "http":
            for _ in range(4):  # More than the listener holds.
                other = waiting.enter_context(socket.socket())
                other.setblocking(False)
                other.connect_ex(listener.getsockname())
        address = f"{scheme}://127.0.0.1:{listener.getsockname()[1]}"
        seconds, cost, _ = time_until_unavailable(monkeypatch, address)
    assert LIMIT <= seconds < LIMIT + 1
    assert cost == 0


# Validation


def test_a_valid_analysis_is_read(ai):
    [first, second] = adapter.read_analysis(json.dumps(analysis()), OPTIONS, CRITERIA)
    assert (first.option, second.option) == ("option_1", "option_2")
    assert first.pros == ["Near work"]
    assert (first.risks[0].likelihood, first.risks[0].impact) == ("low", "high")
    assert next((s.criterion, s.score, s.reason) for s in first.scores) == ("criterion_1", 4, "Rents are low")


def test_without_criteria_an_analysis_has_no_scores():
    answer = analysis()
    for option in answer["options"]:
        option["scores"] = []
    assert len(adapter.read_analysis(json.dumps(answer), OPTIONS, [])) == 2


def test_texts_are_trimmed_and_a_reason_is_one_line():
    answer = analysis()
    answer["options"][0] |= {"short_term": "  Moving \n"}
    answer["options"][0]["scores"][0]["reason"] = " Rents\n are  low "
    first = adapter.read_analysis(json.dumps(answer), OPTIONS, CRITERIA)[0]
    assert (first.short_term, first.scores[0].reason) == ("Moving", "Rents are low")


INVALID = {
    "an extra Option": lambda a: a["options"].append(a["options"][0] | {"option": "option_3"}),
    "an Option twice": lambda a: a["options"].append(a["options"][0]),
    "an Option is missing": lambda a: a["options"].pop(),
    "an unknown Option": lambda a: a["options"][1].update(option="option_9"),
    "an extra field at the top": lambda a: a.update(secrets="all"),
    "an extra field in an Option": lambda a: a["options"][1].update(secrets="all"),
    "an extra field in a risk": lambda a: a["options"][1]["risks"][0].update(secrets="all"),
    "an extra field in a score": lambda a: a["options"][1]["scores"][0].update(secrets="all"),
    **{
        f"no entry in {section}": lambda a, section=section: a["options"][1].update({section: []})
        for section in ("pros", "cons", "risks", "questions")
    },
    "an empty text": lambda a: a["options"][1].update(long_term=" \n"),
    "a text that is too long": lambda a: a["options"][1].update(long_term="x" * 1001),
    "a character that can't be saved": lambda a: a["options"][1].update(long_term="a\x00b"),
    "half a character": lambda a: a["options"][1].update(long_term="a\ud800b"),
    "an unknown impact": lambda a: a["options"][1]["risks"][0].update(impact="certain"),
    "a score is 0": lambda a: a["options"][1]["scores"][0].update(score=0),
    "a score is 6": lambda a: a["options"][1]["scores"][0].update(score=6),
    "a score is text": lambda a: a["options"][1]["scores"][0].update(score="4"),
    "a score is 3.5": lambda a: a["options"][1]["scores"][0].update(score=3.5),
    "a score is true": lambda a: a["options"][1]["scores"][0].update(score=True),
    "a score twice": lambda a: a["options"][1]["scores"].append(a["options"][1]["scores"][0]),
    "a score is missing": lambda a: a["options"][1]["scores"].pop(),
    "a score for an unknown Criterion": lambda a: a["options"][1]["scores"][0].update(criterion="cost"),
}


@pytest.mark.parametrize("what", INVALID)
def test_an_invalid_analysis_is_refused_without_showing_it(what):
    answer = deepcopy(analysis())
    INVALID[what](answer)
    with pytest.raises(InvalidAnswerError) as raised:
        adapter.read_analysis(json.dumps(answer), OPTIONS, CRITERIA)
    assert raised.value.__cause__ is None
    assert "Near work" not in str(raised.value)


@pytest.mark.parametrize(
    "text", [None, "", "Sorry, no.", "[]", "null", "{}", '```json\n{"options": []}\n```']
)
def test_a_text_that_is_not_the_agreed_json_is_refused(text):
    with pytest.raises(InvalidAnswerError):
        adapter.read_analysis(text, OPTIONS, CRITERIA)
    with pytest.raises(InvalidAnswerError):
        adapter.read_suggestions(text, [])


def test_one_to_five_new_suggestions_are_valid():
    for names in (["Cost"], ["Cost", "Space", "Light", "Noise", "Garden"]):
        read = adapter.read_suggestions(json.dumps(suggestions(*names)), ["Commute"])
        assert [(s.name, s.reason) for s in read] == [(name, "It matters") for name in names]


@pytest.mark.parametrize(
    "names",
    [[], ["A", "B", "C", "D", "E", "F"], ["Cost", " commute "], ["Cost", "cost"], ["x" * 201], [" "]],
    ids=["none", "six", "one that is there", "one twice", "too long", "empty"],
)
def test_other_suggestions_are_refused(names):
    with pytest.raises(InvalidAnswerError):
        adapter.read_suggestions(json.dumps(suggestions(*names)), ["Commute"])
