"""Verdict of a judged attempt: a pure function of test results (spec 8.5).

| Outcome    | Condition                                                                 |
|------------|---------------------------------------------------------------------------|
| passed     | all hidden tests pass and no regression                                   |
| partial    | at least half of the hidden tests pass and no regression, or all hidden   |
|            | tests pass with at least one regression                                   |
| failed     | anything else, including a timeout caused by the submission               |
| not_judged | the attempt could not be judged; it does not consume an attempt           |
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ukemi.domain.models import (
    TestOutcome,
    TestRunResult,
    Verdict,
    VerdictFlag,
    VerdictOutcome,
    VerdictReason,
)

if TYPE_CHECKING:
    from collections.abc import Collection


def outcome_for(hidden_passed: int, hidden_total: int, regressions: int) -> VerdictOutcome:
    """Map counts to an outcome (the table of spec 8.5).

    Raises:
        ValueError: A count is negative, or more tests passed than exist, or there is no
            hidden test (such an exercise is invalid and must never be published).
    """
    if hidden_total <= 0:
        raise ValueError("an exercise needs at least one hidden test")
    if not 0 <= hidden_passed <= hidden_total or regressions < 0:
        raise ValueError("inconsistent verdict counts")
    all_pass = hidden_passed == hidden_total
    if all_pass and regressions == 0:
        return VerdictOutcome.PASSED
    if regressions == 0 and 2 * hidden_passed >= hidden_total:
        return VerdictOutcome.PARTIAL
    if all_pass:
        return VerdictOutcome.PARTIAL
    return VerdictOutcome.FAILED


def judge_run(
    run: TestRunResult,
    hidden_ids: Collection[str],
    pass_to_pass: Collection[str],
    *,
    unstable: bool = False,
) -> Verdict:
    """Compute the verdict of one sandbox run.

    A hidden test counts as passed only if the run reports it passed: a test missing from the
    report (collection error, crash) counts as failed. A regression is a ``pass_to_pass`` test
    that did not pass.

    Args:
        run: Parsed result of the run, after the single re-run of failed hidden tests.
        hidden_ids: Every hidden test id.
        pass_to_pass: Existing tests that pass on the exercise branch.
        unstable: True when a hidden test passed only on the re-run.

    Returns:
        The verdict.
    """
    total = len(hidden_ids)
    flags = frozenset({VerdictFlag.UNSTABLE}) if unstable else frozenset()
    if run.output_too_large:
        return Verdict(VerdictOutcome.FAILED, 0, total, 0, VerdictReason.OUTPUT_TOO_LARGE, flags)
    if run.timed_out:
        return Verdict(VerdictOutcome.FAILED, 0, total, 0, VerdictReason.TIMEOUT, flags)
    outcomes = run.as_dict()
    passed = sum(1 for test_id in hidden_ids if outcomes.get(test_id) is TestOutcome.PASSED)
    regressions = sum(
        1 for test_id in pass_to_pass if outcomes.get(test_id) is not TestOutcome.PASSED
    )
    return Verdict(outcome_for(passed, total, regressions), passed, total, regressions, None, flags)


def not_judged(reason: VerdictReason, hidden_total: int) -> Verdict:
    """A verdict that records why an attempt was not judged; it consumes no attempt."""
    return Verdict(VerdictOutcome.NOT_JUDGED, 0, hidden_total, 0, reason)


def merge_rerun(first: TestRunResult, rerun: TestRunResult) -> tuple[TestRunResult, bool]:
    """Fold the re-run of failed hidden tests into the first run (spec 8.3, step 8).

    A test that passes on the re-run counts as passed; the result is then flagged unstable.

    Returns:
        The merged result and whether any test changed from not passed to passed.
    """
    merged = first.as_dict()
    unstable = False
    for test_id, outcome in rerun.outcomes:
        if outcome is TestOutcome.PASSED and merged.get(test_id) is not TestOutcome.PASSED:
            merged[test_id] = TestOutcome.PASSED
            unstable = True
    result = TestRunResult(
        outcomes=tuple(sorted(merged.items())),
        duration_s=first.duration_s + rerun.duration_s,
        timed_out=first.timed_out,
        output_too_large=first.output_too_large,
    )
    return result, unstable


def failed_hidden(run: TestRunResult, hidden_ids: Collection[str]) -> tuple[str, ...]:
    """Hidden tests that did not pass in ``run``, sorted; the candidates for the re-run."""
    outcomes = run.as_dict()
    return tuple(
        sorted(test_id for test_id in hidden_ids if outcomes.get(test_id) is not TestOutcome.PASSED)
    )
