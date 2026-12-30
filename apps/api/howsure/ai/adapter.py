"""The AI service: what is asked, what it costs, and whether the answer is what was asked for.

A feature calls `prepare`, `send`, and then the `read_` function for its answer.
"""

import asyncio
import json
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal, NamedTuple

import httpx
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from howsure.config import required

PROMPTS = Path(__file__).parents[4] / "prompts"
CONNECT_SECONDS = 5
# With these, the service refused the request before the model did any work.
NO_WORK_STATUSES = {400, 401, 403, 404, 413, 429, 503}
# With these, the request was never sent.
NOT_SENT_ERRORS = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.PoolTimeout,
    httpx.UnsupportedProtocol,
    httpx.LocalProtocolError,
    httpx.InvalidURL,
)


class UnavailableError(Exception):
    """The AI service gave no answer. The message names the kind of failure and holds no text of the user."""

    def __init__(self, kind: str, cost: Decimal = Decimal(0)) -> None:
        super().__init__(kind)
        self.cost = cost  # What the call may have cost.


class InvalidAnswerError(Exception):
    """The answer is not what was asked for. The message never shows any of it."""


# What the features ask for


def _object(**properties: dict[str, Any]) -> dict[str, Any]:
    names = list(properties)
    return {"type": "OBJECT", "properties": properties, "required": names, "propertyOrdering": names}


def _list(items: dict[str, Any], **limits: int) -> dict[str, Any]:
    return {"type": "ARRAY", "items": items} | limits


STRING = {"type": "STRING"}
LEVEL = {"type": "STRING", "enum": ["low", "medium", "high"]}
SUGGESTIONS_SCHEMA = _object(criteria=_list(_object(name=STRING, reason=STRING), minItems=1, maxItems=5))
ANALYSIS_SCHEMA = _object(
    options=_list(
        _object(
            option=STRING,
            pros=_list(STRING, minItems=1),
            cons=_list(STRING, minItems=1),
            risks=_list(_object(text=STRING, likelihood=LEVEL, impact=LEVEL), minItems=1),
            short_term=STRING,
            long_term=STRING,
            cost_benefit=STRING,
            questions=_list(STRING, minItems=1),
            scores=_list(
                _object(
                    criterion=STRING, score={"type": "INTEGER", "minimum": 1, "maximum": 5}, reason=STRING
                )
            ),
        )
    )
)


class Model(NamedTuple):
    """Prices are in dollars per million tokens. Thinking counts as output."""

    input_price: Decimal
    output_price: Decimal
    thinking_level: str | None = None

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (input_tokens * self.input_price + output_tokens * self.output_price) / 1_000_000


MODELS = {
    "gemini-3-5-flash-lite": Model(Decimal("0.30"), Decimal("2.50")),
    # It thinks little, because an analysis should take less than 20 seconds.
    "gemini-4-neon": Model(Decimal(3), Decimal(15), thinking_level="LOW"),
}


class Feature(NamedTuple):
    prompt: str
    schema: dict[str, Any]
    model_setting: str
    default_model: str
    most_output_tokens: int  # Thinking included.
    timeout: float  # Seconds for one call. There can be two, because an invalid answer is retried.


FEATURES = {
    "criteria-suggestion": Feature(
        prompt="criteria-suggestion/v1.md",
        schema=SUGGESTIONS_SCHEMA,
        model_setting="AI_SMALL_MODEL",
        default_model="gemini-3-5-flash-lite",
        most_output_tokens=4_000,
        timeout=15,
    ),
    "decision-analysis": Feature(
        prompt="decision-analysis/v1.md",
        schema=ANALYSIS_SCHEMA,
        model_setting="AI_DECISION_MODEL",
        default_model="gemini-4-neon",
        most_output_tokens=16_000,
        timeout=30,
    ),
}


# The call


@dataclass(frozen=True)
class Call:
    """One request that is ready to be sent, as often as needed."""

    feature: str
    model: str
    highest_cost: Decimal
    timeout: float
    url: str = field(repr=False)
    token: str = field(repr=False)
    body: bytes = field(repr=False)


class Reply(NamedTuple):
    text: str | None  # None when the model gave no text or didn't finish it.
    input_tokens: int | None  # None when the service didn't say.
    output_tokens: int | None
    cost: Decimal


def _setting(name: str) -> str:
    try:
        return required(name)
    except RuntimeError as error:
        raise UnavailableError(str(error)) from error


def _prompt(name: str) -> str:
    try:
        return (PROMPTS / name).read_text("utf-8")
    except OSError as error:
        raise UnavailableError(f"the prompt {name} can't be read: {type(error).__name__}") from error


def prepare(feature: str, data: dict[str, Any]) -> Call:
    """User text is only ever in `data`, which goes into the user's turn and nowhere else."""
    asked = FEATURES[feature]
    base_url, token = _setting("NEON_AI_GATEWAY_BASE_URL"), _setting("NEON_AI_GATEWAY_TOKEN")
    name = os.environ.get(asked.model_setting) or asked.default_model
    if name not in MODELS:
        raise UnavailableError(f"{asked.model_setting} names a model without a known price")
    model = MODELS[name]
    config = {
        "responseMimeType": "application/json",
        "responseSchema": asked.schema,
        "maxOutputTokens": asked.most_output_tokens,
    }
    if model.thinking_level:
        config["thinkingConfig"] = {"thinkingLevel": model.thinking_level}
    content = {
        "systemInstruction": {"parts": [{"text": _prompt(asked.prompt)}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(data, ensure_ascii=False)}]}],
        "generationConfig": config,
    }
    body = json.dumps(content, ensure_ascii=False).encode()
    return Call(
        feature=feature,
        model=name,
        # A token is at least one byte, so there can't be more of them than bytes.
        highest_cost=model.cost(len(body), asked.most_output_tokens),
        timeout=asked.timeout,
        url=f"{base_url.rstrip('/')}/gemini/v1beta/models/{name}:generateContent",
        token=token,
        body=body,
    )


async def _received(call: Call) -> bytes:
    """httpx limits only each wait, so the whole is timed here. At the limit the connection is closed.

    That needs asyncio: a thread that waits for the network can't be stopped.
    """
    sending = False

    async def notice(event: str, info: dict[str, Any]) -> None:
        nonlocal sending
        # A proxy is first sent a CONNECT, which holds nothing for the AI.
        if event.endswith(".send_request_headers.started") and info["request"].method == b"POST":
            sending = True

    headers = {"authorization": f"Bearer {call.token}", "content-type": "application/json"}
    try:
        async with (
            asyncio.timeout(call.timeout),
            httpx.AsyncClient(timeout=httpx.Timeout(None, connect=CONNECT_SECONDS)) as client,
            client.stream(
                "POST", call.url, content=call.body, headers=headers, extensions={"trace": notice}
            ) as response,
        ):
            if not response.is_success:
                cost = Decimal(0) if response.status_code in NO_WORK_STATUSES else call.highest_cost
                raise UnavailableError(f"HTTP {response.status_code}", cost)
            return await response.aread()
    except TimeoutError as error:
        kind = httpx.ReadTimeout if sending else httpx.ConnectTimeout
        raise kind("the whole call took too long") from error


def send(call: Call) -> Reply:
    """Takes up to `call.timeout` seconds, so no database transaction may be open."""
    try:
        content = asyncio.run(_received(call))
    except NOT_SENT_ERRORS as error:
        raise UnavailableError(type(error).__name__) from error
    except httpx.HTTPError as error:
        # The model may have been at work.
        raise UnavailableError(type(error).__name__, call.highest_cost) from error
    generated, billed = _parsed(_Generated, content), _parsed(_Billed, content)
    text = generated.text() if generated else None
    if billed is None:
        return Reply(text, None, None, call.highest_cost)
    usage = billed.usageMetadata
    output_tokens = usage.candidatesTokenCount + usage.thoughtsTokenCount
    cost = MODELS[call.model].cost(usage.promptTokenCount, output_tokens)
    return Reply(text, usage.promptTokenCount, output_tokens, cost)


# What the service sends. Its field names are kept. A count of zero can be left out.

Count = Annotated[int, Field(ge=0, lt=2**31)]


class _Part(BaseModel):
    text: str = ""
    thought: bool = False


class _Content(BaseModel):
    parts: list[_Part] = []


class _Candidate(BaseModel):
    content: _Content = _Content()
    finishReason: str | None = None


class _Generated(BaseModel):
    candidates: list[_Candidate] = []

    def text(self) -> str | None:
        if not self.candidates or self.candidates[0].finishReason != "STOP":
            return None
        return "".join(part.text for part in self.candidates[0].content.parts if not part.thought) or None


class _Usage(BaseModel):
    promptTokenCount: Count
    candidatesTokenCount: Count = 0
    thoughtsTokenCount: Count = 0


class _Billed(BaseModel):
    usageMetadata: _Usage


def _parsed[M: BaseModel](model: type[M], content: bytes) -> M | None:
    try:
        return model.model_validate_json(content)
    except ValidationError:
        return None


# What the model must answer. The lengths are those that the user's own texts have.


def _one_line(text: str) -> str:
    return " ".join(text.split())


# Postgres can't save the character NUL.
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]*$")
]
Line = Annotated[Text, AfterValidator(_one_line)]
Name = Annotated[Line, Field(max_length=200)]
Level = Literal["low", "medium", "high"]


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Suggestion(_Answer):
    name: Name
    reason: Line


class _Suggestions(_Answer):
    criteria: Annotated[list[Suggestion], Field(min_length=1, max_length=5)]


class Risk(_Answer):
    text: Text
    likelihood: Level
    impact: Level


class ProposedScore(_Answer):
    criterion: str
    score: Annotated[int, Field(ge=1, le=5)]
    reason: Line


class OptionAnalysis(_Answer):
    option: str
    pros: Annotated[list[Text], Field(min_length=1)]
    cons: Annotated[list[Text], Field(min_length=1)]
    risks: Annotated[list[Risk], Field(min_length=1)]
    short_term: Text
    long_term: Text
    cost_benefit: Text
    questions: Annotated[list[Text], Field(min_length=1)]
    scores: list[ProposedScore]


class _Analysis(_Answer):
    options: list[OptionAnalysis]


def _read[M: _Answer](model: type[M], text: str | None) -> M:
    if text is None:
        raise InvalidAnswerError("there is no whole text")
    try:
        return model.model_validate_json(text)
    except ValidationError:
        # The error would show the answer, so it is not passed on.
        raise InvalidAnswerError("the text does not have the agreed shape") from None


def read_suggestions(text: str | None, existing: Iterable[str]) -> list[Suggestion]:
    """`existing` are the names of the Criteria that the Decision already has."""
    suggestions = _read(_Suggestions, text).criteria
    names = [_one_line(name).casefold() for name in (*existing, *(s.name for s in suggestions))]
    if any(names.count(suggestion.name.casefold()) > 1 for suggestion in suggestions):
        raise InvalidAnswerError("a suggested Criterion is already there")
    return suggestions


def read_analysis(text: str | None, options: list[str], criteria: list[str]) -> list[OptionAnalysis]:
    """`options` and `criteria` are the identifiers that were sent. Each must be there exactly once."""
    analysed = _read(_Analysis, text).options
    if sorted(each.option for each in analysed) != sorted(options):
        raise InvalidAnswerError("the Options are not those that were sent")
    if any(sorted(score.criterion for score in each.scores) != sorted(criteria) for each in analysed):
        raise InvalidAnswerError("the scores are not one for each Criterion")
    return analysed
