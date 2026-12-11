"""Whether an area would hold if one person were missing (knowledge-model.md, 12.3 to 12.5).

Measured, it holds when 2 people or more passed a drill on it in the last 90 days. Without 3
people tried, git estimates it: its key authors on the team, the truck factor as Avelino et al.
define it, limited to the team and computed exactly up to 3 people.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations
from typing import TYPE_CHECKING, Final

from ukemi.domain.knowledge import DAY, State, authors
from ukemi.domain.measurement import outcome
from ukemi.domain.priority import Source

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import datetime

    from ukemi.domain.knowledge import ModelParams, ModuleHistory
    from ukemi.domain.measurement import Attempt
    from ukemi.domain.priority import Assessment

PROVEN_WINDOW_DAYS: Final = 90
HOLDS_AT: Final = 2  # proven people, or key authors, so that one of them can be away
MAX_EXACT: Final = 3
MORE_THAN_THREE: Final = MAX_EXACT + 1  # "more than 3 key authors": above every exact count


class Verdict(StrEnum):
    """Would the area hold if one person were missing?"""

    HOLDS = "holds"
    ONE = "one"
    NOBODY = "nobody"


@dataclass(frozen=True, slots=True)
class Continuity:
    """An area's verdict, with the counts behind it; ``proven`` exists only when measured."""

    verdict: Verdict
    measured: bool
    tried: int
    proven: int | None
    key_authors: int


# The riskiest first (12.5): measured verdicts are surer than estimated ones.
_SEVERITY: Final = {
    (Verdict.NOBODY, True): 0,
    (Verdict.ONE, True): 1,
    (Verdict.NOBODY, False): 2,
    (Verdict.ONE, False): 3,
    (Verdict.HOLDS, False): 4,
    (Verdict.HOLDS, True): 5,
}


def key_authors(
    modules: Sequence[str],
    histories: Mapping[str, ModuleHistory],
    team: frozenset[str],
    params: ModelParams,
) -> int:
    """The truck factor of the area, limited to the team, exact up to 3 (12.3).

    The smallest set of 0, 1, 2 or 3 team members whose departure leaves more than half of the
    modules without a team author; ``MORE_THAN_THREE`` when no set of 3 is enough. Only the
    authors of a module with at most 3 team authors can empty one, so only they are tried.
    """
    held = [frozenset(authors(histories[module], params) & team) for module in modules]
    candidates = sorted({who for people in held if len(people) <= MAX_EXACT for who in people})
    for size in range(MAX_EXACT + 1):
        for leaving in combinations(candidates, size):
            gone = frozenset(leaving)
            if 2 * sum(1 for people in held if people <= gone) > len(held):
                return size
    return MORE_THAN_THREE


def proven_people(
    modules: Sequence[str], attempts: Sequence[Attempt], now: datetime
) -> tuple[int, int]:
    """``tried`` and ``proven`` on the area over the 90 days before ``now``, sharp (12.4)."""
    members = frozenset(modules)
    since = now - PROVEN_WINDOW_DAYS * DAY
    by_person: dict[str, list[Attempt]] = {}
    for attempt in attempts:
        if attempt.module in members and since < attempt.judged_at <= now:
            by_person.setdefault(attempt.person, []).append(attempt)
    outcomes = [outcome(tries) for tries in by_person.values()]
    return len(outcomes), sum(1 for o in outcomes if o.passed)


def continuity(tried: int, proven: int, key_authors_on_team: int, min_group: int) -> Continuity:
    """The verdict: measured from ``min_group`` people tried, estimated from git below (12.5)."""
    measured = tried >= min_group
    count = proven if measured else key_authors_on_team
    verdict = Verdict.HOLDS if count >= HOLDS_AT else Verdict.ONE if count == 1 else Verdict.NOBODY
    return Continuity(verdict, measured, tried, proven if measured else None, key_authors_on_team)


def severity(area: Continuity) -> int:
    """The rank of a verdict, the riskiest at 0; ties go by lines, then by key, elsewhere."""
    return _SEVERITY[area.verdict, area.measured]


def measured_well_known_share(
    areas: Sequence[Sequence[str]], assessments: Mapping[str, Assessment]
) -> float | None:
    """The lines of modules measured well known, out of the lines of the given areas."""
    modules = [module for area in areas for module in area]
    total = sum(assessments[module].lines for module in modules)
    known = sum(
        assessments[m].lines
        for m in modules
        if assessments[m].state is State.WELL_KNOWN and assessments[m].source is Source.MEASURED
    )
    return known / total if total else None
