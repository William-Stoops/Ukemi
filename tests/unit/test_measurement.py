"""The measurement from drills (knowledge-model.md, section 4)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from ukemi.domain.knowledge import ModelParams, State
from ukemi.domain.measurement import Attempt, measure

PARAMS = ModelParams()
NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)


def attempt(person, passed, days_ago=0, *, exercise="2026-W50-a1b2", minutes=30, module="m.py"):
    when = NOW - timedelta(days=days_ago)
    return Attempt(module, person, exercise, passed, when, minutes if passed else None)


def test_under_three_participants_only_the_counts_are_known():
    (result,) = measure([attempt("ann", True), attempt("bo", False)], NOW, PARAMS).values()
    assert (result.exercises, result.participants, result.passed) == (1, 2, 1)
    assert (result.rate, result.state, result.median_minutes) == (None, None, None)


@pytest.mark.parametrize(
    ("outcomes", "days_ago", "state"),
    [
        ((True, True, True), 0, State.WELL_KNOWN),
        ((True, True, True), 45, State.FRAGILE),  # a pass 45 days old counts for half
        ((True, True, False), 0, State.FRAGILE),
        ((True, False, False), 0, State.BARELY_KNOWN),
        ((False, False, False), 0, State.NOBODY_KNOWS),
    ],
)
def test_passes_fade_like_memory(outcomes, days_ago, state):
    attempts = [attempt(p, ok, days_ago) for p, ok in zip("abc", outcomes, strict=True)]
    assert measure(attempts, NOW, PARAMS)["m.py"].state is state


def test_each_person_counts_once_with_the_best_attempt_of_their_latest_exercise():
    attempts = [
        attempt("ann", True, 100, exercise="old"),  # an older exercise: replaced
        attempt("ann", False, 10, exercise="new", minutes=50),
        attempt("ann", True, 9, exercise="new", minutes=50),  # the second try passed
        attempt("bo", True, 5, minutes=20),
        attempt("cy", True, 5, minutes=40),
        attempt("dee", False, 5),
    ]
    result = measure(attempts, NOW, PARAMS)["m.py"]
    assert (result.exercises, result.participants, result.passed) == (3, 4, 3)
    assert result.median_minutes == 40  # of 50, 20 and 40
    expected = (2 ** (-9 / 45) + 2 * 2 ** (-5 / 45)) / 4
    assert result.rate == pytest.approx(expected)


def test_attempts_after_the_report_date_do_not_count():
    later = [attempt(p, True, -3) for p in "abc"]
    assert measure(later, NOW, PARAMS) == {}
