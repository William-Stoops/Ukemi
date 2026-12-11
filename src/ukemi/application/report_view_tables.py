"""The overview's tables, folds, header and footer (report-design.md, 3, 4.4 and 4.5).

Pure texts, tested without HTML. A count of passes appears only for an area measured from 3
people (knowledge-model.md, section 9).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.application.report_text import count, long_date, percent, short_date, thousands
from ukemi.domain.knowledge import State
from ukemi.domain.priority import Source
from ukemi.domain.suggestion import Status

if TYPE_CHECKING:
    from datetime import datetime

    from ukemi.application.report import Report
    from ukemi.application.report_areas import AreaLayer, AreaReport

STATE_LABELS: Final = {
    State.WELL_KNOWN: "Well known",
    State.FRAGILE: "Fragile",
    State.BARELY_KNOWN: "Barely known",
    State.NOBODY_KNOWS: "Nobody knows",
}
RISK: Final = {State.NOBODY_KNOWS: 0, State.BARELY_KNOWN: 1, State.FRAGILE: 2, State.WELL_KNOWN: 3}
NONE: Final = "\N{EN DASH}"
SUBTITLE: Final = "The riskiest first. Open an area to see its drills and its files."
FOOTER: Final = (
    "Counts only: no names, no e-mails, no logins. Drill results appear once 3 people have "
    "taken a drill on an area."
)
_SLUG_GAP: Final = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True, slots=True)
class AreaRow:
    """A row of the tables of areas (4.4)."""

    name: str
    slug: str
    path: str
    state: State
    state_measured: bool
    state_label: str
    proven: int | None  # shown as figures and `{proven} of {tried}`, only when measured
    tried: int
    people: str | None  # `Fewer than 3 drilled` or `No drill yet` when not measured
    parts: tuple[tuple[State, Source, int], ...]
    ai: str
    last_drill: str
    lines: str


@dataclass(frozen=True, slots=True)
class FileRow:
    """A row of `All files` (4.5)."""

    path: str
    slug: str
    area: str
    state: str
    source: str
    lines: str
    authors: int
    exercises: int


def header(repo: str, team_size: int, now: datetime) -> str:
    """The right side of the header (3)."""
    return f"{repo}, team of {team_size}. {long_date(now)}."


def table_title(layer: AreaLayer) -> str:
    """`Critical areas`, or `Suggested areas` when nothing is confirmed."""
    confirmed = any(r.status is Status.CONFIRMED for r in layer.areas)
    return "Critical areas" if confirmed else "Suggested areas"


def rows(reports: tuple[AreaReport, ...], now: datetime) -> tuple[AreaRow, ...]:
    """The rows of a table of areas, in the given order."""
    return tuple(_row(r, now) for r in reports)


def other_areas(layer: AreaLayer) -> tuple[AreaReport, ...]:
    """The areas off the dashboard, the worst state first, then the most lines."""
    shown = {r.area.key for r in layer.dashboard}
    rest = [r for r in layer.areas if r.area.key not in shown]
    return tuple(sorted(rest, key=lambda r: (RISK[r.figures.state], -r.figures.lines, r.area.key)))


def _row(report: AreaReport, now: datetime) -> AreaRow:
    figures, c, area = report.figures, report.continuity, report.area
    label = STATE_LABELS[figures.state]
    if c.measured:
        people = None
    elif c.tried:
        people = "Fewer than 3 drilled"
    else:
        people = "No drill yet"
    return AreaRow(
        name=area.name,
        slug=area.slug,
        path=area.display_path,
        state=figures.state,
        state_measured=figures.state_measured,
        state_label=label,
        proven=c.proven if c.measured else None,
        tried=c.tried,
        people=people,
        parts=figures.code_by_state,
        ai=NONE if figures.ai_share is None else f"{percent(figures.ai_share)}%",
        last_drill="No drill yet"
        if figures.last_drill is None
        else short_date(figures.last_drill, now),
        lines=thousands(figures.lines),
    )


def module_slug(path: str) -> str:
    """The slug of a file's view, `module-{slug}`, from its path."""
    return _SLUG_GAP.sub("-", path.lower()).strip("-") or "module"


def files(report: Report, layer: AreaLayer) -> tuple[FileRow, ...]:
    """Every module, by path (4.5)."""
    area_of = {m: r.area.name for r in layer.areas for m in r.area.modules}
    return tuple(
        FileRow(
            a.path, module_slug(a.path), area_of.get(a.path, ""), STATE_LABELS[a.state],
            a.source.value, thousands(a.lines), a.estimate.knowers,
            a.measurement.exercises if a.measurement else 0,
        )
        for a in sorted(report.assessments, key=lambda a: a.path)
    )  # fmt: skip


def method(report: Report, version: str) -> tuple[str, ...]:
    """The paragraphs of `How this report is made` (4.5)."""
    unknown = len(report.unknown_co_authors)
    trailers = (
        (
            f"Commit trailers name {count(unknown, 'co-author')} not on the list of known AI "
            "agents; those commits count as their authors' own.",
        )
        if unknown
        else ()
    )
    return (
        "An area is a top-level package of your code, or the paths you name under areas in "
        ".ukemi.yml. Its state is the state of most of its lines.",
        "Estimated states come from git history: the current team members who are authors of a "
        "module (Avelino et al., 2016), and whether they remember it, with a half-life of 45 "
        "days since their last change that grows with repeated changes. Forgetting lowers an "
        "estimate by one step at most: only drills can show that nobody knows code that someone "
        "on the team wrote. Changes written by AI agents count for nobody. Measured states come "
        "from drills, fade the same way, and replace the estimate once at least 3 people have "
        "done an exercise on the module. The report shows counts only: no names, no e-mails.",
        "A person is proven on an area when their most recent drill there, in the last 90 days "
        "and without an AI assistant, passed. Pass counts appear once 3 people have taken a drill "
        "on the area. An area holds when 2 people or more are proven, so that one of them can be "
        "away.",
        "Without a drill result, the board shows the area's key authors on the team: the fewest "
        "people whose departure would leave most of its files without an author. This is the "
        "truck factor as Avelino et al. (2016) define it, computed exactly up to 3 people rather "
        "than with their greedy estimate.",
        "Ukemi suggests that an area must not fail when two of four signals point to it: many "
        "files depend on it, it changes and breaks often, it touches the outside, it handles "
        "requests. You confirm it in critical_paths.",
        *trailers,
        f"Generated by Ukemi {version} on {long_date(report.now)}. Everything was computed on "
        "this computer from the repository; this file makes no network request.",
    )
