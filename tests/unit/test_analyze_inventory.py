import pytest

from ukemi.application.analyze import inventory_from_runs, usable_inventory
from ukemi.domain.errors import NotEligibleError
from ukemi.domain.models import TestOutcome, TestRunResult

P, F = TestOutcome.PASSED, TestOutcome.FAILED


def run(outcomes, **kwargs):
    return TestRunResult(tuple(sorted(outcomes.items())), 3.0, **kwargs)


def test_flaky_and_failing_tests_are_separated():
    inventory = inventory_from_runs(run({"a": P, "b": F, "c": F}), run({"a": P, "b": P, "c": F}))
    assert inventory.flaky == {"b"}
    assert inventory.failing == {"c"}
    assert inventory.stable_ids == {"a"}


def test_a_green_suite_is_usable():
    tests = {f"t{i}": P for i in range(40)}
    second = dict(tests, t0=F)
    assert usable_inventory(run(tests), run(second)).flaky == {"t0"}


@pytest.mark.parametrize(
    ("first", "second", "message"),
    [
        (run({}, timed_out=True), None, "timeout_minutes"),
        (run({}, output_too_large=True), None, "5 MB"),
        (run({}), run({}), "no test"),
        (run({"a": F}), run({"a": F}), "red"),
        (run({"a": P, "b": P}), run({"a": F, "b": P}), "flaky"),
    ],
)
def test_unusable_suites_publish_nothing(first, second, message):
    with pytest.raises(NotEligibleError, match=message):
        usable_inventory(first, second)
