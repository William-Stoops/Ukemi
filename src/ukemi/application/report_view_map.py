"""What the architecture view says (report-design.md, section 6), tested without HTML.

The drawing's geometry comes from domain/archmap_layout.py; this module gives each box its
texts and the page its sentences.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.application.report_text import both, count, thousands
from ukemi.application.report_view_area import entry_kinds, why
from ukemi.application.report_view_board import LABELS
from ukemi.application.report_view_tables import STATE_LABELS, AreaRow, rows
from ukemi.domain.archmap import OTHER_SERVICES
from ukemi.domain.continuity import Verdict
from ukemi.domain.suggestion import Status

if TYPE_CHECKING:
    from datetime import datetime

    from ukemi.application.report_areas import AreaLayer, AreaReport
    from ukemi.domain.knowledge import State

SUBTITLE: Final = (
    "Ukemi reads your imports, your history and the libraries each area calls. A thick border "
    "marks an area that must not fail."
)
HEADING: Final = "How your areas depend on each other"
NARROW: Final = "Scroll sideways to see the whole map."
LEGEND: Final = (
    "Must not fail, confirmed",
    "Must not fail, suggested by Ukemi",
    "Path from an entry point",
    "Bottom edge: how well the team knows it",
)
FOUND_SUBTITLE: Final = (
    "Areas whose failure reaches outside your code or stops a request. Confirm what Ukemi "
    "suggests: drills then pick it more often."
)
SIGNALS: Final = (
    (
        "Many files depend on it",
        "The more code imports an area, the further a crash spreads.",
        "Network measures on the dependency graph found critical binaries in Windows Server 2003 "
        "better than complexity metrics (Zimmermann and Nagappan, 2008).",
    ),
    (
        "It changes and breaks often",
        "Fixes and reverts in the last 90 days, read from commit messages.",
        "Relative churn predicted defect density in Windows Server 2003 (Nagappan and Ball, 2005).",
    ),
    (
        "It touches the outside",
        "It calls a database, a payment service, a queue or another service.",
        "Read from the libraries it imports.",
    ),
    (
        "It handles requests",
        "An entry point is in it, or a file with an entry point imports it.",
        "Read from routes, workers, command-line entry points and imports.",
    ),
)
DECIDES: Final = (
    "Ukemi suggests an area when two of these signals point to it, and never one you listed "
    "under not_critical."
)


@dataclass(frozen=True, slots=True)
class AreaBox:
    """An area on the map: its texts, its border and the colour of its bottom edge."""

    key: str
    name: str
    slug: str
    path: str
    line: str
    kinds: str | None  # the third line of an entry area that is neither confirmed nor suggested
    state: State
    measured: bool  # whether the state is measured, for its ball
    status: Status
    label: str  # the link's `aria-label`


@dataclass(frozen=True, slots=True)
class CategoryBox:
    """A kind of outside service on the map, with the libraries that reach it."""

    label: str
    libraries: str


@dataclass(frozen=True, slots=True)
class Fold:
    """How to confirm or dismiss a suggested area: two sentences around the lines to copy."""

    confirm: str
    lines: tuple[str, ...]
    dismiss: str


@dataclass(frozen=True, slots=True)
class FoundRow:
    """A row of `What Ukemi found` (6.3)."""

    area: AreaRow  # the name, the link and the proven people, as in the overview
    why: str
    dependents: str
    fixes: str
    fold: Fold | None  # for a suggested area; a confirmed one is `In critical_paths`


def title(layer: AreaLayer) -> str:
    """The view's `<h1>` (6.1)."""
    confirmed = [r for r in layer.areas if r.status is Status.CONFIRMED]
    suggested = sum(1 for r in layer.areas if r.status is Status.SUGGESTED)
    unproven = [r for r in confirmed if _nobody(r)]
    if unproven:
        worst = max(unproven, key=lambda r: (r.figures.lines, r.area.key)).area.name
        if len(confirmed) == 1:
            return f"{worst} must not fail, and nobody has proven they can work on it."
        return (
            f"{len(confirmed)} areas must not fail. {worst} is one of them, and nobody has "
            "proven they can work on it."
        )
    if confirmed:
        more = f" Ukemi suggests {suggested} more." if suggested else ""
        return f"{count(len(confirmed), 'area')} must not fail.{more}"
    if suggested == 1:
        return "Ukemi suggests that 1 area must not fail. Confirm it below."
    if suggested:
        return f"Ukemi suggests that {suggested} areas must not fail. Confirm them below."
    return "Ukemi found no area that must not fail."


def _nobody(report: AreaReport) -> bool:
    return report.continuity.measured and report.continuity.verdict is Verdict.NOBODY


def note(layer: AreaLayer) -> str | None:
    """What the map leaves out (6.2); nothing when it draws every area."""
    in_sentence = {r.area.name: r.area.in_sentence for r in layer.areas}
    parts = []
    if layer.shared:
        names = [in_sentence.get(name, name) for name in layer.shared]
        parts.append(f"Left out: {both(names, shown=len(names))}, used by most areas.")
    left_out = layer.map.left_out
    if left_out == 1:
        parts.append("1 area that no must-not-fail area touches is left out.")
    elif left_out:
        parts.append(f"{left_out} areas that no must-not-fail area touches are left out.")
    return " ".join(parts) or None


def area_boxes(layer: AreaLayer) -> tuple[AreaBox, ...]:
    """The areas the map draws, in its order."""
    by_key = {r.area.key: r for r in layer.areas}
    return tuple(_box(by_key[key]) for key in layer.map.areas if key in by_key)


def _box(report: AreaReport) -> AreaBox:
    area, c, figures = report.area, report.continuity, report.figures
    state = STATE_LABELS[figures.state]
    if c.measured:
        line = f"{state}, {c.proven} proven"
    elif figures.state_measured:
        line = f"{state}, measured"
    else:
        line = f"{state}, estimated"
    kinds = None
    if report.status is Status.NONE and report.entry_kinds:
        named = entry_kinds(report.entry_kinds)
        kinds = named[0].upper() + named[1:]
    verdict = LABELS[c.verdict] + ("" if c.measured else ", probably")
    label = f"{area.name}: {state.lower()}, {verdict.lower()}"
    if report.status is Status.CONFIRMED:
        label += ", must not fail"
    return AreaBox(
        area.key, area.name, area.slug, area.display_path, line, kinds, figures.state,
        figures.state_measured, report.status, label,
    )  # fmt: skip


def category_boxes(layer: AreaLayer) -> tuple[CategoryBox, ...]:
    """The kinds of outside service the drawn areas call, with their libraries."""
    drawn = set(layer.map.areas)
    libraries: dict[str, set[str]] = {label: set() for label in layer.map.categories}
    for report in layer.areas:
        if report.area.key not in drawn:
            continue
        for label, found in report.touched:
            shown = label if label in libraries else OTHER_SERVICES
            libraries.setdefault(shown, set()).update(found)
    return tuple(
        CategoryBox(label, ", ".join(sorted(libraries[label]))) for label in layer.map.categories
    )


def links(layer: AreaLayer) -> tuple[str, ...]:
    """The hidden list under the map: one sentence per link it draws."""
    names = {r.area.key: r.area.name for r in layer.areas}
    imports = [f"{names[a]} imports {names[b]}." for a, b in layer.map.edges]
    calls = [f"{names[a]} calls {label}." for a, label in layer.map.outside]
    return (*imports, *calls)


def found(layer: AreaLayer, now: datetime) -> tuple[FoundRow, ...]:
    """`What Ukemi found`: the confirmed areas, then the suggested ones (6.3)."""
    confirmed = [r for r in layer.areas if r.status is Status.CONFIRMED]
    suggested = [r for r in layer.areas if r.status is Status.SUGGESTED]
    chosen = (*confirmed, *suggested)
    return tuple(
        FoundRow(
            row,
            _reasons(report),
            thousands(report.figures.dependents),
            thousands(report.fixes_90),
            fold(report) if report.status is Status.SUGGESTED else None,
        )
        for report, row in zip(chosen, rows(chosen, now), strict=True)
    )


def _reasons(report: AreaReport) -> str:
    if not report.signals:
        return "You listed it in critical_paths."
    return " ".join(text for _, text in why(report)[1])


def fold(report: AreaReport) -> Fold:
    """The lines that confirm or dismiss a suggested area: every glob of a declared one."""
    globs = report.area.globs
    lines = tuple(f'  - "{glob}"' for glob in globs)
    if len(globs) == 1:
        return Fold(
            "To confirm, add this line under critical_paths in .ukemi.yml:",
            lines,
            "To dismiss, add it under not_critical instead.",
        )
    return Fold(
        "To confirm, add these lines under critical_paths in .ukemi.yml:",
        lines,
        "To dismiss, add them under not_critical instead.",
    )
