"""The area layer of the report, from what BuildReport computed for today (knowledge-model.md, 12).

Each area gets its figures, fixes, continuity, entry points, outside services, signals and
status; the map gets its graph. Everything here calls the pure domain; the only reading is the
`pyproject.toml` the caller hands in, parsed with tomllib.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ukemi.domain.archmap import MapInput, map_graph
from ukemi.domain.areas import AreaFigures, AreaInputs, area_figures, assign_areas
from ukemi.domain.continuity import continuity, key_authors, proven_people, severity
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

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import datetime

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
class AreaLayer:
    """The areas, the riskiest first, the map's graph, and what the command reports."""

    areas: tuple[AreaReport, ...]
    map: MapGraph
    shared: tuple[str, ...]  # the names of the shared libraries, for the map's note
    unmatched: tuple[str, ...]
    shadowed: tuple[Shadowed, ...]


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
    return AreaLayer(tuple(reports), graph, names, assigned.unmatched, assigned.shadowed)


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
