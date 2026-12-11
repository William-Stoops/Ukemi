"""States, importance, where to look first and the share of well-known code (sections 5-8)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ukemi.domain.knowledge import Estimate, State
from ukemi.domain.measurement import Measurement
from ukemi.domain.priority import (
    Source,
    assess,
    look_first,
    monthly_samples,
    well_known_share,
)

ESTIMATES = {
    "a.py": Estimate(State.NOBODY_KNOWS, 0, 0, None, 0),
    "b.py": Estimate(State.FRAGILE, 1, 0, None, 1),
    "c.py": Estimate(State.WELL_KNOWN, 2, 0, None, 2),
    "d.py": Estimate(State.BARELY_KNOWN, 0, 1, None, 1),
}
LINES = {"a.py": 100, "b.py": 300, "c.py": 600, "d.py": 100}


def test_measurement_prevails_only_with_enough_participants():
    measured = {
        "c.py": Measurement(2, 4, 1, 0.25, State.BARELY_KNOWN, 30),
        "d.py": Measurement(1, 2, 2, None, None, None),  # 2 participants: the estimate stays
    }
    a, b, c, d = assess(LINES, ESTIMATES, measured, set(), {}, {})
    assert (c.state, c.source) == (State.BARELY_KNOWN, Source.MEASURED)
    assert (d.state, d.source) == (State.BARELY_KNOWN, Source.ESTIMATED)
    assert (a.source, b.source) == (Source.ESTIMATED, Source.ESTIMATED)


def test_importance_weighs_critical_paths_imports_and_changes():
    a, b, c, d = assess(
        LINES, ESTIMATES, {}, {"b.py"}, {"a.py": 4, "b.py": 2}, {"a.py": 1, "d.py": 10}
    )
    assert a.importance == pytest.approx(1 + 0.1)
    assert b.importance == pytest.approx(2 + 0.5)
    assert c.importance == 0
    assert d.importance == pytest.approx(1)
    assert (a.priority, b.priority, c.priority, d.priority) == pytest.approx((6.3, 3.5, 0, 4))
    assert [x.path for x in look_first((a, b, c, d))] == ["a.py", "d.py", "b.py"]


def test_ties_go_to_the_larger_module_then_the_path_and_five_at_most():
    lines = {f"m{i}.py": 10 * (i % 3) + 10 for i in range(8)}
    estimates = dict.fromkeys(lines, Estimate(State.NOBODY_KNOWS, 0, 0, None, 0))
    first = look_first(assess(lines, estimates, {}, set(), {}, {}))
    assert [x.path for x in first] == ["m2.py", "m5.py", "m1.py", "m4.py", "m7.py"]


def test_the_share_of_well_known_code_counts_lines():
    assert well_known_share(assess(LINES, ESTIMATES, {}, set(), {}, {})) == pytest.approx(
        600 / 1100
    )
    assert well_known_share(()) == 0


@pytest.mark.parametrize(
    ("now", "first", "fourth"),
    [
        (datetime(2026, 12, 11, tzinfo=UTC), datetime(2026, 1, 11, tzinfo=UTC), (4, 11)),
        (datetime(2027, 3, 31, tzinfo=UTC), datetime(2026, 4, 30, tzinfo=UTC), (7, 31)),
    ],
)
def test_twelve_monthly_samples_end_today_and_keep_the_day_when_they_can(now, first, fourth):
    samples = monthly_samples(now)
    assert len(samples) == 12
    assert (samples[0], samples[-1]) == (first, now)
    assert (samples[3].month, samples[3].day) == fourth
    assert datetime(2027, 2, 28, tzinfo=UTC) in monthly_samples(datetime(2027, 3, 31, tzinfo=UTC))
