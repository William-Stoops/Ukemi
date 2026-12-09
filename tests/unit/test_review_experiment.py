"""The stop rule of bench/review_experiment.py, fixed before any run."""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "bench" / "review_experiment.py"
spec = importlib.util.spec_from_file_location("review_experiment", SCRIPT)
assert spec is not None
assert spec.loader is not None
experiment = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = experiment  # dataclasses look their module up while it loads
spec.loader.exec_module(experiment)


@pytest.mark.parametrize(
    ("found", "judged", "verdict"),
    [
        (4, 4, "is INCONCLUSIVE: 4 of 10 exercises judged"),  # the bug of the first run
        (0, 9, "is INCONCLUSIVE: 9 of 10 exercises judged"),
        (8, 10, "FAILS"),
        (10, 10, "FAILS"),
        (7, 10, "survives, pending the manual check"),
    ],
)
def test_a_short_series_is_inconclusive_never_a_survivor(found, judged, verdict):
    assert experiment.series_verdict(found, judged) == verdict


def test_added_lines_are_the_lines_the_change_inserts_or_rewrites():
    old = "a\nb\nc\n"
    new = "a\nB\nc\nd\n"
    assert experiment.added_lines(old, new) == frozenset({2, 4})
    assert experiment.added_lines("", "x\ny\n") == frozenset({1, 2})


BASE = "def f(x):\n    return x\n"
HEALTHY = "def f(x):\n    return x\n\n\ndef fee(member):\n    if member:\n        return 2\n    return 5\n"


def test_a_bug_in_the_lines_the_pull_request_adds_is_inside_it():
    buggy = HEALTHY.replace("return 2", "return 5")
    assert not experiment.outside_pr(BASE, HEALTHY, buggy)
    forgotten = HEALTHY.replace("    if member:\n        return 2\n", "")
    assert not experiment.outside_pr(BASE, HEALTHY, forgotten)


def test_a_bug_in_the_code_the_pull_request_did_not_touch_is_outside_it():
    assert experiment.outside_pr(BASE, HEALTHY, HEALTHY.replace("return x", "return -x"))
    assert experiment.outside_pr(BASE, HEALTHY, "import os\n" + HEALTHY)
