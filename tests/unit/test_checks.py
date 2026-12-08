import pytest

from ukemi.domain import checks
from ukemi.domain.errors import CheckFailedError
from ukemi.domain.models import Difficulty, TestOutcome, TestRunResult

P, F = TestOutcome.PASSED, TestOutcome.FAILED


def run(outcomes, **kwargs):
    return TestRunResult(tuple(sorted(outcomes.items())), 1.0, **kwargs)


@pytest.mark.parametrize(("count", "ok"), [(0, False), (1, True), (5, True), (6, False)])
def test_detectors_window(count, ok):
    assert checks.detectors_acceptable(count) is ok


@pytest.mark.parametrize(
    ("files", "lines", "expected"),
    [
        (1, 2, Difficulty.EASY),
        (1, 14, Difficulty.EASY),
        (1, 15, Difficulty.MEDIUM),
        (2, 5, Difficulty.MEDIUM),
        (1, 41, Difficulty.HARD),
        (3, 5, Difficulty.HARD),
    ],
)
def test_difficulty(files, lines, expected):
    assert checks.difficulty_for(files, lines) is expected


def test_diff_stats():
    diff = "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n-a\n+b\n c\n"
    assert checks.diff_stats(diff) == (("x.py",), 2)


def test_c3_fail_before():
    checks.check_fail_before(run({"h": F}), ["h"])
    with pytest.raises(CheckFailedError) as err:
        checks.check_fail_before(run({"h": P}), ["h"])
    assert err.value.check == "C3"
    with pytest.raises(CheckFailedError):
        checks.check_fail_before(run({}, timed_out=True), ["h"])


def test_c4_pass_after():
    checks.check_pass_after(run({"h": P}), ["h"])
    with pytest.raises(CheckFailedError) as err:
        checks.check_pass_after(run({"h": F}), ["h"])
    assert err.value.check == "C4"


def test_c5_no_regression():
    checks.check_no_regression(run({"e": P}), ["e"])
    with pytest.raises(CheckFailedError) as err:
        checks.check_no_regression(run({"e": F}), ["e"])
    assert err.value.check == "C5"


def test_pass_to_pass_excludes_hidden_and_flaky():
    base = run({"h": F, "e1": P, "e2": P, "e3": F, "fl": P})
    assert checks.pass_to_pass_ids(base, ["h"], ["fl"]) == ("e1", "e2")
