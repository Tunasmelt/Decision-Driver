"""Option Scores, the best Options, and which single weight changes would make another Option win."""

from collections.abc import Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

WEIGHTS = SCORES = range(1, 6)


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
    """0 to 100. Each cell is (weight, score). None without cells or with an empty one."""
    reached = possible = 0
    for weight, score in cells:
        if score is None:
            return None
        reached += weight * score
        possible += weight * max(SCORES)
    return Fraction(100 * reached, possible) if possible else None


def evaluate[O: Hashable, C: Hashable](
    weights: Mapping[C, int], scores: Mapping[tuple[O, C], int], options: Sequence[O]
) -> Evaluation[O, C]:
    """`scores` holds the filled cells. `best` and `changes` leave out Options without an Option Score."""

    def scored(weights: Mapping[C, int]) -> dict[O, Fraction | None]:
        return {
            option: option_score((weight, scores.get((option, of))) for of, weight in weights.items())
            for option in options
        }

    option_scores = scored(weights)
    best = _best(option_scores)
    changes = []
    for criterion, weight in weights.items():
        for changed in (weight - 1, weight + 1):
            if changed in WEIGHTS:
                winners = _best(scored({**weights, criterion: changed}))
                if len(winners) == 1 and winners != best:
                    changes.append(WeightChange(criterion, changed, winners[0]))
    return Evaluation(option_scores, best, changes)


def _best[O: Hashable](option_scores: Mapping[O, Fraction | None]) -> list[O]:
    """Several when they tie, none when fewer than two Options have an Option Score."""
    reached = {option: score for option, score in option_scores.items() if score is not None}
    if len(reached) < 2:
        return []
    highest = max(reached.values())
    return [option for option, score in reached.items() if score == highest]
