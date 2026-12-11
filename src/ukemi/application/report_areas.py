"""The area layer of the report, from what BuildReport computed for today (knowledge-model.md, 12).

Each area gets its figures, fixes, continuity, entry points, outside services, signals and
status; the map gets its graph. Everything here calls the pure domain; the only reading is the
`pyproject.toml` the caller hands in, parsed with tomllib.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Final

from ukemi.application.report_modules import ModuleFacts, module_facts
from ukemi.domain.archmap import MapInput, map_graph
from ukemi.domain.areas import AreaFigures, AreaInputs, area_figures, assign_areas
from ukemi.domain.continuity import (
    PROVEN_WINDOW_DAYS,
    continuity,
    key_authors,
    measured_well_known_share,
    proven_people,
    severity,
)
from ukemi.domain.knowledge import DAY
from ukemi.domain.profiling import imported_names, module_name
from ukemi.domain.signals import EntryKind, entry_points, fixes, script_modules
from ukemi.domain.suggestion import (
    AreaFacts,
    Category,
    Signal,
    Status,
    area_edges,
    judge,
    shared_libraries,
    touched,
)
from ukemi.side_effects import side_effects

RECENT_DAYS: Final = 30
MAX_RECENT: Final = 5

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from ukemi.domain.archmap import MapGraph
    from ukemi.domain.areas import Area, DeclaredArea, Shadowed
    from ukemi.domain.authorship import AuthoredCommit
    from ukemi.domain.continuity import Continuity
    from ukemi.domain.knowledge import ModelParams, ModuleHistory
    from ukemi.domain.measurement import Attempt
    from ukemi.domain.priority import Assessment


@dataclass(frozen=True, slots=True)
class AreaReport:
    """Everything the views say about one area."""

    area: Area
    figures: AreaFigures
    fixes_90: int
    continuity: Continuity
    entry_kinds: frozenset[EntryKind]
    touched: tuple[tuple[str, tuple[str, ...]], ...]
    signals: frozenset[Signal]
    status: Status


@dataclass(frozen=True, slots=True)
class DrillTaken:
    """One exercise with an attempt in the last 30 days, dated by its first attempt."""

    day: datetime
    area: Area
    people: int


@dataclass(frozen=True, slots=True)
class DrillStats:
    """What the overview says about drills: people and time over 90 days, recent drills."""

    people_90: int
    minutes_90: int | None
    recent: tuple[DrillTaken, ...]  # the most recent first, 5 at most


@dataclass(frozen=True, slots=True)
class AreaLayer:
    """The areas, the riskiest first, the map's graph, and what the command reports."""

    areas: tuple[AreaReport, ...]
    map: MapGraph
    shared: tuple[str, ...]  # the names of the shared libraries, for the map's note
    unmatched: tuple[str, ...]
    shadowed: tuple[Shadowed, ...]
    drills: DrillStats
    measured_share: float | None  # of the dashboard's lines, measured well known (8.2)
    measured_share_t3: float | None  # the same three months ago
    modules: Mapping[str, ModuleFacts]
    attempts: tuple[Attempt, ...] = ()  # read for timelines of drills, never shown by person

    @property
    def dashboard(self) -> tuple[AreaReport, ...]:
        """The confirmed areas; without any, the suggested ones; in severity order."""
        confirmed = tuple(r for r in self.areas if r.status is Status.CONFIRMED)
        return confirmed or tuple(r for r in self.areas if r.status is Status.SUGGESTED)


@dataclass(frozen=True, slots=True)
class LayerInputs:
    """What BuildReport hands over for today."""

    sources: Mapping[str, str]
    roots: tuple[str, ...]
    declared: tuple[DeclaredArea, ...]
    critical_paths: tuple[str, ...]
    not_critical: tuple[str, ...]
    assessments: Mapping[str, Assessment]
    histories: Mapping[str, ModuleHistory]
    team: frozenset[str]
    attempts: Sequence[Attempt]
    graph: Mapping[str, frozenset[str]]
    commits: Sequence[AuthoredCommit]
    known_agents: tuple[str, ...]
    now: datetime
    params: ModelParams
    pyproject: str | None
    past: Mapping[str, Assessment] | None = None  # the assessments at T3 (12.12)
    person: Callable[[str, str], str] | None = None  # how BuildReport tells people apart


def build_area_layer(given: LayerInputs) -> AreaLayer:
    """Assign the modules to areas and say, for each, what the views need."""
    assigned = assign_areas(given.sources, given.roots, given.declared)
    areas = assigned.areas
    inputs = AreaInputs(
        given.assessments, given.histories, given.team, given.attempts, given.graph,
        given.commits, given.known_agents, given.now, given.params,
    )  # fmt: skip
    figures = {area.key: area_figures(area, inputs) for area in areas}
    kinds = _entry_points(given)
    outside = _outside(given)
    edges = area_edges(areas, given.graph)
    shared = shared_libraries([area.key for area in areas], edges)
    entry_modules = {module for module, found in kinds.items() if found}
    facts = {
        area.key: AreaFacts(
            lines=figures[area.key].lines,
            dependents=figures[area.key].dependents,
            fixes_90=fixes(area.modules, given.commits, given.now),
            touched=touched([name for m in area.modules for name in outside[m]], _catalogue()),
            entry_kinds=frozenset(kind for m in area.modules for kind in kinds[m]),
            called_by_entry=any(
                given.graph.get(m, frozenset()) & set(area.modules) for m in entry_modules
            ),
            shared=area.key in shared,
        )
        for area in areas
    }
    judged = judge(areas, facts, given.critical_paths, given.not_critical)
    reports = [_report(area, figures[area.key], facts[area.key], judged[area.key].signals,
                       judged[area.key].status, given) for area in areas]  # fmt: skip
    reports.sort(key=lambda r: (severity(r.continuity), -r.figures.lines, r.area.key))
    graph = map_graph(
        MapInput(
            keys=tuple(area.key for area in areas),
            confirmed=frozenset(r.area.key for r in reports if r.status is Status.CONFIRMED),
            suggested=frozenset(r.area.key for r in reports if r.status is Status.SUGGESTED),
            entry=frozenset(r.area.key for r in reports if r.entry_kinds),
            shared=shared,
            dependents={key: f.dependents for key, f in figures.items()},
            edges=edges,
            touched={key: tuple(label for label, _ in f.touched) for key, f in facts.items()},
            catalogue=tuple(category.label for category in _catalogue()),
        )
    )
    names = tuple(sorted(area.name for area in areas if area.key in shared))
    confirmed = [r.area.modules for r in reports if r.status is Status.CONFIRMED]
    board = confirmed or [r.area.modules for r in reports if r.status is Status.SUGGESTED]
    past = given.past or {}
    return AreaLayer(
        tuple(reports),
        graph,
        names,
        assigned.unmatched,
        assigned.shadowed,
        drill_stats(given.attempts, assigned.by_module(), given.now),
        measured_well_known_share(board, given.assessments) if board else None,
        measured_well_known_share([[m for m in a if m in past] for a in board], past)
        if board and past
        else None,
        module_facts(
            given.commits,
            given.graph,
            given.team,
            given.person or _by_email,
            given.known_agents,
            given.now,
        ),
        tuple(given.attempts),
    )


def _by_email(_name: str, email: str) -> str:
    return email.lower()


def drill_stats(
    attempts: Sequence[Attempt], areas: Mapping[str, Area], now: datetime
) -> DrillStats:
    """People and minutes over 90 days, and the drills of the last 30 (8.2)."""
    window = [a for a in attempts if now - PROVEN_WINDOW_DAYS * DAY < a.judged_at <= now]
    last: dict[tuple[str, str], Attempt] = {}
    for attempt in sorted(window, key=lambda a: a.judged_at):
        last[attempt.person, attempt.exercise] = attempt
    minutes = [a.minutes for a in last.values() if a.minutes is not None]
    recent = []
    for exercise in {a.exercise for a in attempts if now - RECENT_DAYS * DAY < a.judged_at <= now}:
        tries = [a for a in attempts if a.exercise == exercise and a.judged_at <= now]
        first = min(tries, key=lambda a: a.judged_at)
        if first.module in areas:
            people = len({a.person for a in tries})
            recent.append(DrillTaken(first.judged_at, areas[first.module], people))
    recent.sort(key=lambda d: (d.day, d.area.key), reverse=True)
    return DrillStats(
        len({a.person for a in window}),
        sum(minutes) if minutes else None,
        tuple(recent[:MAX_RECENT]),
    )


def _report(
    area: Area,
    figures: AreaFigures,
    facts: AreaFacts,
    signals: frozenset[Signal],
    status: Status,
    given: LayerInputs,
) -> AreaReport:
    tried, proven = proven_people(area.modules, given.attempts, given.now)
    tf = key_authors(area.modules, given.histories, given.team, given.params)
    verdict = continuity(tried, proven, tf, given.params.min_group)
    return AreaReport(
        area, figures, facts.fixes_90, verdict, facts.entry_kinds, facts.touched, signals, status
    )


def _entry_points(given: LayerInputs) -> dict[str, frozenset[EntryKind]]:
    scripts = script_modules(_scripts(given.pyproject))
    found = {}
    for path, text in given.sources.items():
        name = module_name(path, given.roots)
        found[path] = entry_points(
            path, text, is_script=name is not None and name.dotted in scripts
        )
    return found


def _scripts(pyproject: str | None) -> list[str]:
    """The targets of `[project.scripts]`; none when the file is absent or does not parse."""
    if pyproject is None:
        return []
    try:
        project = tomllib.loads(pyproject).get("project", {})
    except tomllib.TOMLDecodeError:
        return []
    scripts = project.get("scripts", {}) if isinstance(project, dict) else {}
    return (
        [value for value in scripts.values() if isinstance(value, str)]
        if isinstance(scripts, dict)
        else []
    )


def _outside(given: LayerInputs) -> dict[str, frozenset[str]]:
    """The names each module imports from outside the repository."""
    names = {path: module_name(path, given.roots) for path in given.sources}
    own = {name.dotted.split(".")[0] for name in names.values() if name is not None}
    found = {}
    for path, text in given.sources.items():
        name = names[path]
        imported = imported_names(text, name) if name is not None else frozenset()
        found[path] = frozenset(i for i in imported if i.split(".")[0] not in own)
    return found


def _catalogue() -> tuple[Category, ...]:
    return tuple(Category(c.id, c.label, c.imports) for c in side_effects().categories)
