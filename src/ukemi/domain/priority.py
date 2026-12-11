"""Each module's state, its importance, and where to look first (knowledge-model.md, 5 to 8).

Measurement prevails: a module measured by enough drill participants takes the measured state,
whatever git says. Importance never changes a state; it decides which modules come first.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from ukemi.domain.knowledge import Estimate, State

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping
    from datetime import datetime

    from ukemi.domain.measurement import Measurement

RISK: Final = {
    State.WELL_KNOWN: 0,
    State.FRAGILE: 1,
    State.BARELY_KNOWN: 2,
    State.NOBODY_KNOWS: 3,
}
CRITICAL_WEIGHT: Final = 2
LOOK_FIRST: Final = 5
MONTHS: Final = 12


class Source(StrEnum):
    """Where a module's state comes from."""

    ESTIMATED = "estimated"
    MEASURED = "measured"


@dataclass(frozen=True, slots=True)
class Assessment:
    """Everything the report shows about one module."""

    path: str
    lines: int
    state: State
    source: Source
    estimate: Estimate
    measurement: Measurement | None
    critical: bool
    fan_in: int
    churn: int
    importance: float
    priority: float


def assess(
    lines: Mapping[str, int],
    estimates: Mapping[str, Estimate],
    measurements: Mapping[str, Measurement],
    critical: Collection[str],
    fan_in: Mapping[str, int],
    churn: Mapping[str, int],
) -> tuple[Assessment, ...]:
    """Assess every module of ``lines``, in path order."""
    most_imported = max(1, *fan_in.values()) if fan_in else 1
    most_changed = max(1, *churn.values()) if churn else 1
    assessed = []
    for path in sorted(lines):
        measured = measurements.get(path)
        source = Source.MEASURED if measured and measured.state else Source.ESTIMATED
        state = measured.state if measured and measured.state else estimates[path].state
        importance = (
            CRITICAL_WEIGHT * (path in critical)
            + fan_in.get(path, 0) / most_imported
            + churn.get(path, 0) / most_changed
        )
        assessed.append(
            Assessment(
                path=path,
                lines=lines[path],
                state=state,
                source=source,
                estimate=estimates[path],
                measurement=measured,
                critical=path in critical,
                fan_in=fan_in.get(path, 0),
                churn=churn.get(path, 0),
                importance=importance,
                priority=RISK[state] * (1 + importance),
            )
        )
    return tuple(assessed)


def look_first(assessments: Iterable[Assessment]) -> tuple[Assessment, ...]:
    """The modules of highest priority: ties to the larger module, then to the path."""
    ranked = sorted(
        (a for a in assessments if a.priority > 0),
        key=lambda a: (-a.priority, -a.lines, a.path),
    )
    return tuple(ranked[:LOOK_FIRST])


def well_known_share(assessments: Iterable[Assessment]) -> float:
    """The share of lines in well-known modules; 0 for a repository without lines."""
    total = known = 0
    for assessment in assessments:
        total += assessment.lines
        known += assessment.lines if assessment.state is State.WELL_KNOWN else 0
    return known / total if total else 0.0


def monthly_samples(now: datetime) -> tuple[datetime, ...]:
    """``now`` and the same day of each of the eleven months before, oldest first.

    A day the month does not have becomes its last day (31 March, then 28 or 29 February).
    """
    samples = []
    for back in range(MONTHS - 1, -1, -1):
        year, month_index = divmod(now.year * MONTHS + now.month - 1 - back, MONTHS)
        month = month_index + 1
        day = min(now.day, calendar.monthrange(year, month)[1])
        samples.append(now.replace(year=year, month=month, day=day))
    return tuple(samples)
