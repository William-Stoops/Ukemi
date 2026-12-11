"""What a file's view says (report-design.md, section 7), tested without HTML.

The view shows no count of passes: the measured state, its Harvey ball, says what drills found
(knowledge-model.md, section 9).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.application.report_text import MONTH_NAMES, count, long_date, thousands
from ukemi.application.report_view_area import quoted, within
from ukemi.application.report_view_tables import STATE_LABELS, module_slug
from ukemi.domain.knowledge import State
from ukemi.domain.priority import Source
from ukemi.domain.suggestion import Status

if TYPE_CHECKING:
    from datetime import datetime

    from ukemi.application.report_areas import AreaReport
    from ukemi.application.report_modules import Change, ModuleFacts
    from ukemi.domain.areas import Area
    from ukemi.domain.priority import Assessment

MAX_NEIGHBOURS: Final = 5


@dataclass(frozen=True, slots=True)
class Bar:
    """One month of `Lines changed each month`: people at the bottom, agents above."""

    month: str
    people: int
    agents: int
    total: str


@dataclass(frozen=True, slots=True)
class Neighbours:
    """One side of `What depends on it`: its heading, 5 files at most, and the rest counted."""

    heading: str
    files: tuple[tuple[str, str], ...]  # each path and the slug of its view
    more: str | None


@dataclass(frozen=True, slots=True)
class Centre:
    """The box between the two sides: the file, its state, and whether its area must not fail."""

    name: str
    state: State
    measured: bool
    text: str
    must_not_fail: bool


def name(area: Area, path: str) -> str:
    """``{file}``: its name, or its path in the area when another file there has the same."""
    base = path.rsplit("/", 1)[-1]
    twins = [m for m in area.modules if m.rsplit("/", 1)[-1] == base]
    return within(area, path) if len(twins) > 1 else base


def title(a: Assessment, file: str) -> str:
    """The file's `<h1>` (7.1)."""
    if a.source is Source.MEASURED:
        return _drills_show(a.state, file)
    if a.state is State.NOBODY_KNOWS:
        return f"Nobody on the team knows {file}."
    if a.state is State.BARELY_KNOWN:
        return f"People on the team changed {file}, but none of them wrote enough of it."
    if a.state is State.FRAGILE and a.estimate.knowers == 1:
        return f"Only one person on the team knows {file}."
    if a.state is State.FRAGILE:
        return f"The authors of {file} on the team are forgetting it."
    return f"{a.estimate.remembering} authors on the team remember {file}."


def _drills_show(state: State, file: str) -> str:
    if state is State.NOBODY_KNOWS:
        return f"Drills show nobody on the team knows {file}."
    return f"Drills show {file} is {state.value}."


def since(a: Assessment, facts: ModuleFacts | None) -> datetime | None:
    """``{date}``: the last change by a team author, otherwise the last human change."""
    if a.estimate.last_author_change is not None:
        return a.estimate.last_author_change
    return facts.last_human if facts else None


def subtitle(a: Assessment, facts: ModuleFacts | None) -> str | None:
    """What agents changed after the last hand that knows it (7.1); nothing without a change."""
    if facts is None or not facts.changes:
        return None
    day = since(a, facts)
    if day is None:
        made = len(facts.changes)
        if made == 1:
            return "No person has changed it: an AI agent made its only change."
        return f"No person has changed it: AI agents made all {made} changes."
    after = _after(facts, day)
    if not after:
        return None
    by_agents = sum(1 for change in after if not change.human)
    if len(after) == 1:
        maker = "an AI agent" if by_agents else "a person"
        return f"Since {long_date(day)}, its only change was written by {maker}."
    return (
        f"Since {long_date(day)}, {by_agents} of its {len(after)} changes were written by "
        "AI agents."
    )


def _after(facts: ModuleFacts, day: datetime) -> tuple[Change, ...]:
    return tuple(change for change in facts.changes if change.at > day)


def bars(facts: ModuleFacts | None) -> tuple[Bar, ...]:
    """The 6 months of the chart, the oldest first; none without facts."""
    if facts is None:
        return ()
    return tuple(
        Bar(MONTH_NAMES[m.month.month - 1][:3], m.people, m.agents, thousands(m.people + m.agents))
        for m in facts.months
    )


def lines_note(a: Assessment, facts: ModuleFacts | None) -> str | None:
    """The sentence under the chart, from the subtitle's ``{date}``."""
    day = since(a, facts)
    if facts is None or day is None:
        return None
    after = _after(facts, day)
    people = sum(change.people for change in after)
    changed = people + sum(change.agents for change in after)
    if not changed:
        return None
    return (
        f"Since {long_date(day)}, people wrote {thousands(people)} of the {thousands(changed)} "
        "changed lines."
    )


def why(a: Assessment, facts: ModuleFacts | None) -> tuple[tuple[str, str], ...]:
    """`Why Ukemi says so`: authors, changes over 12 months, and drills (7.2)."""
    return (
        ("Authors", _authors(a)),
        ("Changes, last 12 months", _changes(facts)),
        ("Drills", _drills(a)),
    )


def _authors(a: Assessment) -> str:
    written, kept = a.estimate.authors, a.estimate.knowers
    if not written:
        return "Nobody wrote most of it: it has no author."
    if written == 1:
        where = "they are on the team." if kept else "they are not on the team."
        text = f"1 person wrote most of it; {where}"
    else:
        on_team = {0: "none of them is", 1: "1 of them is"}.get(kept, f"{kept} of them are")
        text = f"{written} people wrote most of it; {on_team} on the team."
    last = a.estimate.last_author_change
    if kept and last is not None:
        whose = "Their" if written == 1 else "The"
        by = "" if written == 1 else " by one of them on the team"
        text += f" {whose} last change{by} was on {long_date(last)}."
    return text


def _changes(facts: ModuleFacts | None) -> str:
    if facts is None:
        return "No change in the last 12 months."
    parts = (
        (facts.changes_by_agents, "by AI agents"),
        (facts.changes_by_team, "by people on the team"),
        (facts.changes_by_former, "by people no longer on it"),
    )
    total = sum(number for number, _ in parts)
    if not total:
        return "No change in the last 12 months."
    shown = ", ".join(f"{number} {who}" for number, who in parts if number)
    return f"{count(total, 'change')}: {shown}."


def _drills(a: Assessment) -> str:
    m = a.measurement
    if m is None or not m.exercises:
        return "No drill on this file yet."
    return f"{count(m.exercises, 'exercise')} on this file, {count(m.participants, 'participant')}."


def depends(
    report: AreaReport, a: Assessment, facts: ModuleFacts | None, file: str
) -> tuple[Neighbours, Centre, Neighbours]:
    """`What depends on it`: who imports the file, the file, and what it imports (7.3)."""
    importers = facts.importers if facts else ()
    imports = facts.imports if facts else ()
    confirmed = report.status is Status.CONFIRMED
    state = STATE_LABELS[a.state] + "." + (" In a must-not-fail area." if confirmed else "")
    return (
        _side(importers, f"Imported by {count(len(importers), 'file')}", "No file imports it."),
        Centre(file, a.state, a.source is Source.MEASURED, state, confirmed),
        _side(
            imports,
            f"It imports {count(len(imports), 'file')}",
            "It imports no file of this repository.",
        ),
    )


def _side(paths: tuple[str, ...], heading: str, empty: str) -> Neighbours:
    if not paths:
        return Neighbours(empty, (), None)
    shown = paths[:MAX_NEIGHBOURS]
    rest = len(paths) - len(shown)
    return Neighbours(
        heading,
        tuple((path, module_slug(path)) for path in shown),
        f"and {rest} more" if rest else None,
    )


def importers_line(facts: ModuleFacts | None, file: str) -> str | None:
    """The subtitle of `What depends on it`; none when no file imports it (7.3)."""
    return f"These files import {file}." if facts and facts.importers else None


def crumbs(area: Area, file: str, path: str) -> tuple[tuple[str, str | None], ...]:
    """The breadcrumb, each part with its view; the area is left out when it is this file."""
    here = (file, None)
    if area.modules == (path,):
        return (("Overview", "overview"), here)
    return (("Overview", "overview"), (area.name, f"area-{area.slug}"), here)


def next_line(report: AreaReport) -> str:
    """The text after `Next.` (7.3)."""
    if report.status is Status.CONFIRMED:
        return (
            "Files in must-not-fail areas weigh three times more when ukemi drill new picks "
            "the code."
        )
    return (
        f"Add {quoted(report.area.globs)} to critical_paths if {report.area.in_sentence} "
        "must not fail."
    )
