from fractions import Fraction

import pytest
from howsure.domain import scoring


@pytest.mark.parametrize(
    ("cells", "expected"),
    [
        ([(5, 4), (3, 2)], Fraction(65)),
        ([(1, 1)], Fraction(20)),
        ([(3, 5), (2, 5)], Fraction(100)),
        ([(1, 1), (2, 2)], Fraction(100, 3)),
        ([], None),
        ([(5, 4), (3, None)], None),
    ],
)
def test_option_score_is_exact_and_needs_every_cell(cells, expected):
    assert scoring.option_score(iter(cells)) == expected


def evaluate(weights: dict[str, int], rows: dict[str, list[int | None]]) -> scoring.Evaluation:
    scores = {
        (option, criterion): score
        for option, row in rows.items()
        for criterion, score in zip(weights, row, strict=True)
        if score is not None
    }
    return scoring.evaluate(weights, scores, list(rows))


def changes(evaluation: scoring.Evaluation) -> list[tuple]:
    return [(change.criterion, change.weight, change.best) for change in evaluation.changes]


def test_a_weight_change_is_listed_only_within_1_to_5_and_when_another_option_wins_alone():
    # A = 5x1 + 5x4 + 1x2 = 27, B = 5x4 + 5x1 + 1x1 = 26.
    # Cost 6 is not allowed (28 and 30: B would win). Space 4: 23 and 25, B wins. All others: A still wins.
    evaluation = evaluate({"Cost": 5, "Space": 5, "Light": 1}, {"A": [1, 4, 2], "B": [4, 1, 1]})
    assert evaluation.option_scores == {"A": Fraction(2700, 55), "B": Fraction(2600, 55)}
    assert evaluation.best == ["A"]
    assert changes(evaluation) == [("Space", 4, "B")]


def test_tied_options_are_all_best_and_every_change_that_ends_the_tie_is_listed():
    evaluation = evaluate({"Cost": 3, "Space": 3}, {"A": [4, 2], "B": [2, 4], "C": [1, 1]})
    assert evaluation.best == ["A", "B"]
    assert changes(evaluation) == [("Cost", 2, "B"), ("Cost", 4, "A"), ("Space", 2, "A"), ("Space", 4, "B")]


def test_an_option_with_an_empty_cell_takes_no_part_in_the_result():
    evaluation = evaluate({"Cost": 3, "Space": 3}, {"A": [4, 2], "B": [5, None], "C": [1, 1]})
    assert evaluation.option_scores == {"A": Fraction(60), "B": None, "C": Fraction(20)}
    assert evaluation.best == ["A"]
    assert evaluation.changes == []


@pytest.mark.parametrize(
    ("weights", "rows"),
    [
        ({"Cost": 3}, {}),
        ({"Cost": 3}, {"A": [4]}),
        ({"Cost": 3}, {"A": [4], "B": [None]}),
        ({}, {"A": [], "B": []}),
    ],
)
def test_there_is_no_result_with_fewer_than_two_option_scores(weights, rows):
    evaluation = evaluate(weights, rows)
    assert (evaluation.best, evaluation.changes) == ([], [])
