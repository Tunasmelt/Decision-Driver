"""Option Scores, the best Options, and which single weight changes would make another Option win."""

from collections.abc import Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class WeightChange[O: Hashable, C: Hashable]:
    criterion: C
    weight: int
    best: O


@dataclass(frozen=True)
class Evaluation[O: Hashable, C: Hashable]:
    option_scores: dict[O, Fraction | None]
    best: list[O]
    changes: list[WeightChange[O, C]]


def option_score(cells: Iterable[tuple[int, int | None]]) -> Fraction | None:
    raise NotImplementedError("option_score is not implemented")


def evaluate[O: Hashable, C: Hashable](
    weights: Mapping[C, int], scores: Mapping[tuple[O, C], int], options: Sequence[O]
) -> Evaluation[O, C]:
    raise NotImplementedError("evaluate is not implemented")
