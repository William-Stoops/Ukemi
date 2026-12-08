"""Validation checks shared by every exercise type (spec 7.2 and 7.3).

Each check returns nothing when it passes and raises ``CheckFailedError`` with a detail free of
code and test content when it fails, so the run report can say where a candidate stopped.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from ukemi.domain.errors import CheckFailedError
from ukemi.domain.models import Difficulty, TestOutcome, TestRunResult

if TYPE_CHECKING:
    from collections.abc import Collection

MIN_DETECTORS: Final = 1
MAX_DETECTORS: Final = 5
EASY_MAX_LINES: Final = 15
HARD_MIN_LINES: Final = 40
HARD_FILES: Final = 3


def detectors_acceptable(detecting: int) -> bool:
    """A mutant is kept only if 1 to 5 tests detect it (spec 7.3, step 2).

    Zero means equivalent or untested; more than five means too obvious.
    """
    return MIN_DETECTORS <= detecting <= MAX_DETECTORS


def difficulty_for(files_touched: int, lines_changed: int) -> Difficulty:
    """Easy: 1 file and fewer than 15 lines; hard: above 40 lines or 3 files; else medium."""
    if lines_changed > HARD_MIN_LINES or files_touched >= HARD_FILES:
        return Difficulty.HARD
    if files_touched == 1 and lines_changed < EASY_MAX_LINES:
        return Difficulty.EASY
    return Difficulty.MEDIUM


def diff_stats(diff: str) -> tuple[tuple[str, ...], int]:
    """Files touched and lines changed (added plus removed) by a unified diff."""
    files: list[str] = []
    changed = 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            target = line[4:].split("\t", 1)[0]
            if target != "/dev/null":
                files.append(target.removeprefix("b/"))
        elif line.startswith("--- "):
            continue
        elif line.startswith(("+", "-")):
            changed += 1
    return tuple(sorted(set(files))), changed


def check_fail_before(base: TestRunResult, fail_to_pass: Collection[str]) -> None:
    """C3: on the base tree, every FAIL_TO_PASS test fails or errors."""
    if base.timed_out:
        raise CheckFailedError("C3", "the base run timed out")
    outcomes = base.as_dict()
    passing = [t for t in fail_to_pass if outcomes.get(t) is TestOutcome.PASSED]
    if passing:
        raise CheckFailedError(
            "C3", f"{len(passing)} of {len(fail_to_pass)} hidden tests pass on the base tree"
        )


def check_pass_after(reference: TestRunResult, hidden_ids: Collection[str]) -> None:
    """C4: with the reference applied, every hidden test passes."""
    if reference.timed_out:
        raise CheckFailedError("C4", "the reference run timed out")
    outcomes = reference.as_dict()
    failing = [t for t in hidden_ids if outcomes.get(t) is not TestOutcome.PASSED]
    if failing:
        raise CheckFailedError(
            "C4", f"{len(failing)} of {len(hidden_ids)} hidden tests fail with the reference"
        )


def check_no_regression(reference: TestRunResult, pass_to_pass: Collection[str]) -> None:
    """C5: with the reference applied, the existing suite (minus flaky tests) still passes."""
    outcomes = reference.as_dict()
    broken = [t for t in pass_to_pass if outcomes.get(t) is not TestOutcome.PASSED]
    if broken:
        raise CheckFailedError("C5", f"{len(broken)} existing tests fail with the reference")


def pass_to_pass_ids(
    base: TestRunResult, hidden_ids: Collection[str], excluded: Collection[str]
) -> tuple[str, ...]:
    """Existing tests that pass on the base evaluation tree: the regression baseline.

    Args:
        base: Run of the exercise tree plus the hidden test files, without any fix.
        hidden_ids: Hidden tests, never part of the baseline.
        excluded: Tests known to be flaky; never part of the baseline.
    """
    skip = frozenset(hidden_ids) | frozenset(excluded)
    return tuple(sorted(base.ids_with(TestOutcome.PASSED) - skip))
