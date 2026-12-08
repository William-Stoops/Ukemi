import pytest
from hypothesis import given
from hypothesis import strategies as st

from ukemi.domain.models import (
    TestOutcome,
    TestRunResult,
    VerdictFlag,
    VerdictOutcome,
    VerdictReason,
)
from ukemi.domain.verdict import failed_hidden, judge_run, merge_rerun, not_judged, outcome_for

P, F = TestOutcome.PASSED, TestOutcome.FAILED


def run(outcomes, **kwargs):
    return TestRunResult(tuple(sorted(outcomes.items())), 1.0, **kwargs)


@pytest.mark.parametrize(
    ("passed", "total", "regressions", "expected"),
    [
        (4, 4, 0, VerdictOutcome.PASSED),
        (2, 4, 0, VerdictOutcome.PARTIAL),
        (3, 4, 0, VerdictOutcome.PARTIAL),
        (4, 4, 1, VerdictOutcome.PARTIAL),
        (1, 4, 0, VerdictOutcome.FAILED),
        (3, 4, 1, VerdictOutcome.FAILED),
        (0, 1, 0, VerdictOutcome.FAILED),
    ],
)
def test_outcome_table(passed, total, regressions, expected):
    assert outcome_for(passed, total, regressions) is expected


@pytest.mark.parametrize(
    ("passed", "total", "regressions"), [(0, 0, 0), (5, 4, 0), (-1, 4, 0), (1, 4, -1)]
)
def test_inconsistent_counts_are_rejected(passed, total, regressions):
    with pytest.raises(ValueError):
        outcome_for(passed, total, regressions)


@given(st.integers(1, 50), st.data())
def test_outcome_is_monotonic_in_passed_tests(total, data):
    regressions = data.draw(st.integers(0, 3))
    rank = {VerdictOutcome.FAILED: 0, VerdictOutcome.PARTIAL: 1, VerdictOutcome.PASSED: 2}
    outcomes = [rank[outcome_for(p, total, regressions)] for p in range(total + 1)]
    assert outcomes == sorted(outcomes)


@given(st.integers(1, 50), st.integers(0, 50), st.integers(0, 5))
def test_regressions_never_improve_the_outcome(total, passed, regressions):
    passed = min(passed, total)
    rank = {VerdictOutcome.FAILED: 0, VerdictOutcome.PARTIAL: 1, VerdictOutcome.PASSED: 2}
    assert (
        rank[outcome_for(passed, total, regressions + 1)]
        <= rank[outcome_for(passed, total, regressions)]
    )


def test_missing_hidden_test_counts_as_failed():
    verdict = judge_run(run({"h1": P}), ["h1", "h2"], [])
    assert (verdict.hidden_passed, verdict.hidden_total, verdict.outcome) == (
        1,
        2,
        VerdictOutcome.PARTIAL,
    )


def test_regression_counts_non_passing_baseline_tests():
    verdict = judge_run(
        run({"h1": P, "e1": F, "e2": TestOutcome.SKIPPED}), ["h1"], ["e1", "e2", "e3"]
    )
    assert verdict.regressions == 3
    assert verdict.outcome is VerdictOutcome.PARTIAL


def test_timeout_and_large_output_fail():
    assert judge_run(run({}, timed_out=True), ["h"], []).reason is VerdictReason.TIMEOUT
    large = judge_run(run({}, output_too_large=True), ["h"], [])
    assert (large.outcome, large.reason) == (VerdictOutcome.FAILED, VerdictReason.OUTPUT_TOO_LARGE)


def test_unstable_flag():
    assert VerdictFlag.UNSTABLE in judge_run(run({"h": P}), ["h"], [], unstable=True).flags


def test_merge_rerun_marks_unstable_when_a_test_recovers():
    merged, unstable = merge_rerun(run({"h1": F, "h2": F}), run({"h1": P, "h2": F}))
    assert unstable
    assert merged.as_dict() == {"h1": P, "h2": F}
    _, stable = merge_rerun(run({"h1": F}), run({"h1": F}))
    assert not stable


def test_failed_hidden_lists_missing_and_failing():
    assert failed_hidden(run({"a": P, "b": F}), ["a", "b", "c"]) == ("b", "c")


def test_not_judged():
    verdict = not_judged(VerdictReason.FORBIDDEN_FILE, 3)
    assert verdict.outcome is VerdictOutcome.NOT_JUDGED
    assert verdict.hidden_total == 3
