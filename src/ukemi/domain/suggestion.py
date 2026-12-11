"""Which areas must not fail: confirmed, dismissed, or suggested (knowledge-model.md, 12.8, 12.9).

Four signals point to an area: many modules depend on it, it changes and breaks often, it
touches the outside, it handles requests. Two of them make Ukemi suggest it, unless the team
dismissed it in `not_critical`; `critical_paths` confirms it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from ukemi.domain.paths import matches_any

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from ukemi.domain.areas import Area
    from ukemi.domain.signals import EntryKind

MIN_DEPENDENTS: Final = 5
BREAKS_OFTEN: Final = 2
SIGNALS_TO_SUGGEST: Final = 2
MAX_SUGGESTED: Final = 5
SHARED_SHARE: Final = 0.75
SHARED_FROM_AREAS: Final = 4


class Signal(StrEnum):
    """The four signals, in the order the page lists them."""

    MANY_DEPENDENTS = "S1"
    BREAKS_OFTEN = "S2"
    OUTSIDE = "S3"
    REQUESTS = "S4"


class Status(StrEnum):
    """Whether an area must not fail."""

    CONFIRMED = "confirmed"
    SUGGESTED = "suggested"
    DISMISSED = "dismissed"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class Category:
    """A kind of outside service and the import names that reach it (`side_effects.json`)."""

    id: str
    label: str
    imports: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AreaFacts:
    """What the signals of one area are read from."""

    lines: int
    dependents: int
    fixes_90: int
    touched: tuple[tuple[str, tuple[str, ...]], ...]  # (label, libraries), catalogue order
    entry_kinds: frozenset[EntryKind]
    called_by_entry: bool  # one of its modules is imported by a module with an entry point
    shared: bool


@dataclass(frozen=True, slots=True)
class Judged:
    """An area's signals and status."""

    signals: frozenset[Signal]
    status: Status


def touched(
    imported: Iterable[str], categories: Sequence[Category]
) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """The categories the imported names reach, with the libraries seen, catalogue order."""
    names = sorted(set(imported))
    found = []
    for category in categories:
        seen = sorted(
            {
                entry
                for entry in category.imports
                for name in names
                if name == entry or name.startswith(entry + ".")
            }
        )
        if seen:
            found.append((category.label, tuple(seen)))
    return tuple(found)


def area_edges(
    areas: Sequence[Area], graph: Mapping[str, frozenset[str]]
) -> frozenset[tuple[str, str]]:
    """`(a, b)` by key when a module of area `a` imports a module of area `b`, `a ≠ b`."""
    owner = {module: area.key for area in areas for module in area.modules}
    return frozenset(
        (owner[module], owner[imported])
        for module, imports in graph.items()
        if module in owner
        for imported in imports
        if imported in owner and owner[imported] != owner[module]
    )


def shared_libraries(keys: Sequence[str], edges: frozenset[tuple[str, str]]) -> frozenset[str]:
    """Areas imported by at least 75% of the others, when there are at least 4 areas."""
    if len(keys) < SHARED_FROM_AREAS:
        return frozenset()
    importers = {key: {a for a, b in edges if b == key} for key in keys}
    return frozenset(key for key in keys if len(importers[key]) >= SHARED_SHARE * (len(keys) - 1))


def dependents_threshold(dependents: Sequence[int]) -> int:
    """`max(5, p75)`, `p75` the 75th percentile of the areas' dependents, nearest rank."""
    if not dependents:
        return MIN_DEPENDENTS
    ranked = sorted(dependents)
    p75 = ranked[math.ceil(0.75 * len(ranked)) - 1]
    return max(MIN_DEPENDENTS, p75)


def signals_of(facts: AreaFacts, threshold: int) -> frozenset[Signal]:
    """The signals raised for one area (12.9)."""
    raised = set()
    if facts.dependents >= threshold:
        raised.add(Signal.MANY_DEPENDENTS)
    if facts.fixes_90 >= BREAKS_OFTEN:
        raised.add(Signal.BREAKS_OFTEN)
    if facts.touched:
        raised.add(Signal.OUTSIDE)
    if (facts.entry_kinds or facts.called_by_entry) and not facts.shared:
        raised.add(Signal.REQUESTS)
    return frozenset(raised)


def judge(
    areas: Sequence[Area],
    facts: Mapping[str, AreaFacts],
    critical_paths: tuple[str, ...],
    not_critical: tuple[str, ...],
) -> dict[str, Judged]:
    """Each area's signals and status, by key: at most 5 suggested, the strongest first."""
    threshold = dependents_threshold([facts[area.key].dependents for area in areas])
    raised = {area.key: signals_of(facts[area.key], threshold) for area in areas}
    status: dict[str, Status] = {}
    for area in areas:
        if any(matches_any(module, critical_paths) for module in area.modules):
            status[area.key] = Status.CONFIRMED
        elif area.modules and all(matches_any(module, not_critical) for module in area.modules):
            status[area.key] = Status.DISMISSED
        else:
            status[area.key] = Status.NONE
    candidates = sorted(
        (
            area
            for area in areas
            if status[area.key] is Status.NONE and len(raised[area.key]) >= SIGNALS_TO_SUGGEST
        ),
        key=lambda area: (
            -len(raised[area.key]),
            -facts[area.key].dependents,
            -facts[area.key].lines,
            area.key,
        ),
    )
    for area in candidates[:MAX_SUGGESTED]:
        status[area.key] = Status.SUGGESTED
    return {area.key: Judged(raised[area.key], status[area.key]) for area in areas}
