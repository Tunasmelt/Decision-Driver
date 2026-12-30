"""Routes for Decisions. Every change answers with the whole Decision, so its result is always up to date."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from howsure.api.account import Problem, User
from howsure.api.auth import not_signed_in
from howsure.flows import decisions
from howsure.flows.account import AccountGoneError

Level = Literal["low", "medium", "high"]


class DecisionInShort(BaseModel):
    id: UUID
    title: str
    objective: str
    deadline: date | None
    category: Literal["work", "money", "personal", "people", "other"] | None
    importance: Level | None
    reversibility: Literal["easy", "hard", "one-way"] | None
    status: Literal["open", "decided", "reviewed", "quick", "archived"]
    created_at: datetime


class AnalysisItem(BaseModel):
    """Only a risk has a likelihood and an impact."""

    id: UUID
    section: Literal["pro", "con", "risk", "short_term", "long_term", "cost_benefit", "question"]
    text: str
    likelihood: Level | None
    impact: Level | None
    edited: bool


class Option(BaseModel):
    """`option_score` is null while a cell is empty or there are no Criteria."""

    id: UUID
    name: str
    description: str | None
    rough_cost: str | None
    rough_time: str | None
    is_wait: bool
    option_score: float | None
    analysis: list[AnalysisItem]


class Criterion(BaseModel):
    id: UUID
    name: str
    weight: int


class Score(BaseModel):
    """A filled cell of the Scoring Matrix."""

    option_id: UUID
    criterion_id: UUID
    score: int
    reason: str | None
    by: Literal["user", "ai"]


class WeightChange(BaseModel):
    """With this weight for the Criterion, the Option `best` would win alone."""

    criterion_id: UUID
    weight: int
    best: UUID


class Result(BaseModel):
    """`best` holds several Options when they tie, and none when fewer than two have an Option Score."""

    best: list[UUID]
    changes: list[WeightChange]


class Decision(DecisionInShort):
    wait_option: bool
    options: list[Option]
    criteria: list[Criterion]
    scores: list[Score]
    result: Result


class SuggestedCriterion(BaseModel):
    name: str
    reason: str


class Suggestions(BaseModel):
    """Drafts. None of them is part of the Decision until the user adds it."""

    suggestions: list[SuggestedCriterion]


# What a request holds is checked by the flow, which answers with a sentence for the user.


class NewDecision(BaseModel):
    """`title` and `objective` are needed."""

    title: str | None = None
    objective: str | None = None
    deadline: str | None = None
    category: str | None = None
    importance: str | None = None
    reversibility: str | None = None


class DecisionChanges(NewDecision):
    """Send only the fields to change. `wait_option` switches "do nothing / wait" on or off."""

    wait_option: bool | None = None


class OptionFields(BaseModel):
    """A new Option needs a `name`. For a change, send only the fields to change."""

    name: str | None = None
    description: str | None = None
    rough_cost: str | None = None
    rough_time: str | None = None


class CriterionFields(BaseModel):
    """A new Criterion needs a `name`. Its weight is 3 if left out. For a change, send only what changes."""

    name: str | None = None
    weight: int | None = None


class NewScore(BaseModel):
    """1 to 5, or null to empty the cell."""

    score: int | None


class AnalysisItemChanges(BaseModel):
    """Send only the fields to change."""

    text: str | None = None
    likelihood: str | None = None
    impact: str | None = None


router = APIRouter(
    tags=["decisions"], responses={status: {"model": Problem} for status in (401, 404, 422, 503)}
)
# 429 comes with Retry-After in seconds.
AI_PROBLEMS = {status: {"model": Problem} for status in (429, 502)}


@contextmanager
def _refusals_as_answers() -> Iterator[None]:
    try:
        yield
    except decisions.DecisionRuleError as error:
        raise HTTPException(422, str(error)) from error
    except decisions.DecisionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except decisions.AiLimitError as error:
        raise HTTPException(429, str(error), {"Retry-After": str(error.retry_after)}) from error
    except decisions.AiAnswerError as error:
        raise HTTPException(502, str(error)) from error
    except decisions.AiUnavailableError as error:
        raise HTTPException(503, str(error)) from error
    except AccountGoneError as error:
        raise not_signed_in() from error


@router.get("/decisions", operation_id="list_decisions")
def list_decisions(user: User) -> list[DecisionInShort]:
    """Newest first."""
    with _refusals_as_answers():
        return [DecisionInShort(**decision) for decision in decisions.list_decisions(user.user_id)]


@router.post("/decisions", operation_id="add_decision", status_code=201)
def add_decision(new: NewDecision, user: User) -> Decision:
    with _refusals_as_answers():
        return Decision(**decisions.add_decision(user.user_id, new.model_dump(exclude_unset=True)))


@router.get("/decisions/{decision_id}", operation_id="get_decision")
def get_decision(decision_id: UUID, user: User) -> Decision:
    with _refusals_as_answers():
        return Decision(**decisions.get_decision(user.user_id, decision_id))


@router.patch("/decisions/{decision_id}", operation_id="update_decision")
def update_decision(decision_id: UUID, changes: DecisionChanges, user: User) -> Decision:
    sent = changes.model_dump(exclude_unset=True)
    with _refusals_as_answers():
        return Decision(**decisions.update_decision(user.user_id, decision_id, sent))


@router.post("/decisions/{decision_id}/options", operation_id="add_option", status_code=201)
def add_option(decision_id: UUID, new: OptionFields, user: User) -> Decision:
    sent = new.model_dump(exclude_unset=True)
    with _refusals_as_answers():
        return Decision(**decisions.add_option(user.user_id, decision_id, sent))


@router.patch("/decisions/{decision_id}/options/{option_id}", operation_id="update_option")
def update_option(decision_id: UUID, option_id: UUID, changes: OptionFields, user: User) -> Decision:
    sent = changes.model_dump(exclude_unset=True)
    with _refusals_as_answers():
        return Decision(**decisions.update_option(user.user_id, decision_id, option_id, sent))


@router.delete("/decisions/{decision_id}/options/{option_id}", operation_id="delete_option")
def delete_option(decision_id: UUID, option_id: UUID, user: User) -> Decision:
    """Also deletes its scores and analysis. "Do nothing / wait" can only be switched off."""
    with _refusals_as_answers():
        return Decision(**decisions.delete_option(user.user_id, decision_id, option_id))


@router.post("/decisions/{decision_id}/criteria", operation_id="add_criterion", status_code=201)
def add_criterion(decision_id: UUID, new: CriterionFields, user: User) -> Decision:
    sent = new.model_dump(exclude_unset=True)
    with _refusals_as_answers():
        return Decision(**decisions.add_criterion(user.user_id, decision_id, sent))


@router.patch("/decisions/{decision_id}/criteria/{criterion_id}", operation_id="update_criterion")
def update_criterion(decision_id: UUID, criterion_id: UUID, changes: CriterionFields, user: User) -> Decision:
    sent = changes.model_dump(exclude_unset=True)
    with _refusals_as_answers():
        return Decision(**decisions.update_criterion(user.user_id, decision_id, criterion_id, sent))


@router.delete("/decisions/{decision_id}/criteria/{criterion_id}", operation_id="delete_criterion")
def delete_criterion(decision_id: UUID, criterion_id: UUID, user: User) -> Decision:
    """Also deletes its scores."""
    with _refusals_as_answers():
        return Decision(**decisions.delete_criterion(user.user_id, decision_id, criterion_id))


@router.put("/decisions/{decision_id}/scores/{option_id}/{criterion_id}", operation_id="set_score")
def set_score(decision_id: UUID, option_id: UUID, criterion_id: UUID, new: NewScore, user: User) -> Decision:
    """The cell is the user's from then on."""
    with _refusals_as_answers():
        return Decision(**decisions.set_score(user.user_id, decision_id, option_id, criterion_id, new.score))


@router.post(
    "/decisions/{decision_id}/criteria/suggestions", operation_id="suggest_criteria", responses=AI_PROBLEMS
)
def suggest_criteria(decision_id: UUID, user: User) -> Suggestions:
    """AI suggests 1 to 5 Criteria from the objective. Saves none of them."""
    with _refusals_as_answers():
        return Suggestions(suggestions=decisions.suggest_criteria(user.user_id, decision_id))


@router.post("/decisions/{decision_id}/analysis", operation_id="analyse_decision", responses=AI_PROBLEMS)
def analyse_decision(decision_id: UUID, user: User) -> Decision:
    """AI analyses each Option and proposes scores. What the user edited or filled in stays."""
    with _refusals_as_answers():
        return Decision(**decisions.analyse(user.user_id, decision_id))


@router.patch("/decisions/{decision_id}/analysis/{item_id}", operation_id="update_analysis_item")
def update_analysis_item(
    decision_id: UUID, item_id: UUID, changes: AnalysisItemChanges, user: User
) -> Decision:
    sent = changes.model_dump(exclude_unset=True)
    with _refusals_as_answers():
        return Decision(**decisions.update_analysis_item(user.user_id, decision_id, item_id, sent))


@router.delete("/decisions/{decision_id}/analysis/{item_id}", operation_id="delete_analysis_item")
def delete_analysis_item(decision_id: UUID, item_id: UUID, user: User) -> Decision:
    with _refusals_as_answers():
        return Decision(**decisions.delete_analysis_item(user.user_id, decision_id, item_id))
