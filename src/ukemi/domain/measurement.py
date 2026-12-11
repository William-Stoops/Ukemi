"""The measurement from drills: pass rates that fade like memory (knowledge-model.md, 4).

A pass is evidence that the team could change the module then; it counts less as time goes by,
with the half-life of the estimate. A module's measurement exists only from ``min_group``
participants, so that no result can be traced to a person (spec 1.4, SEC-14).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ukemi.domain.knowledge import DAY, State

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence
    from datetime import datetime

    from ukemi.domain.knowledge import ModelParams


@dataclass(frozen=True, slots=True)
class Attempt:
    """One judged attempt on a change request, as the report counts it (4.1).

    ``person`` is the drill login: it tells people apart across drills and never leaves the
    computation.
    """

    module: str
    person: str
    exercise: str
    passed: bool
    judged_at: datetime
    minutes: int | None
    title: str = ""  # the exercise's, for the area view's timeline of drills


@dataclass(frozen=True, slots=True)
class Measurement:
    """What drills say about one module; ``rate`` and ``state`` need ``min_group`` people."""

    exercises: int
    participants: int
    passed: int
    rate: float | None
    state: State | None
    median_minutes: int | None


@dataclass(frozen=True, slots=True)
class Outcome:
    """A participant's best attempt in their most recent exercise on a module."""

    passed: bool
    judged_at: datetime
    minutes: int | None


def measure(
    attempts: Iterable[Attempt], now: datetime, params: ModelParams
) -> dict[str, Measurement]:
    """Measure every module with at least one judged attempt up to ``now``."""
    by_module: dict[str, list[Attempt]] = {}
    for attempt in attempts:
        if attempt.judged_at <= now:
            by_module.setdefault(attempt.module, []).append(attempt)
    return {module: _measure(items, now, params) for module, items in sorted(by_module.items())}


def _measure(attempts: Sequence[Attempt], now: datetime, params: ModelParams) -> Measurement:
    by_person: dict[str, list[Attempt]] = {}
    for attempt in attempts:
        by_person.setdefault(attempt.person, []).append(attempt)
    outcomes = [outcome(items) for items in by_person.values()]
    exercises = len({attempt.exercise for attempt in attempts})
    passes = [outcome for outcome in outcomes if outcome.passed]
    if len(outcomes) < params.min_group:
        return Measurement(exercises, len(outcomes), len(passes), None, None, None)
    rate = statistics.fmean(
        float(2.0 ** (-((now - o.judged_at) / DAY) / params.half_life_days)) if o.passed else 0.0
        for o in outcomes
    )
    minutes = [o.minutes for o in passes if o.minutes is not None]
    median = round(statistics.median(minutes)) if minutes else None
    return Measurement(
        exercises, len(outcomes), len(passes), rate, _state(rate, len(passes), params), median
    )


def outcome(attempts: Sequence[Attempt]) -> Outcome:
    """The best attempt of the most recent exercise: its first pass, else its last attempt."""
    latest = max(attempts, key=lambda attempt: attempt.judged_at).exercise
    tries = sorted(
        (attempt for attempt in attempts if attempt.exercise == latest),
        key=lambda attempt: attempt.judged_at,
    )
    best = next((attempt for attempt in tries if attempt.passed), tries[-1])
    return Outcome(best.passed, best.judged_at, best.minutes if best.passed else None)


def _state(rate: float, passed: int, params: ModelParams) -> State:
    if passed == 0:
        return State.NOBODY_KNOWS
    if rate >= params.well_known_rate:
        return State.WELL_KNOWN
    if rate >= params.fragile_rate:
        return State.FRAGILE
    return State.BARELY_KNOWN
