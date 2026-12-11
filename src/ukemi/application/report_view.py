"""What the report page says, element by element (report-design.md, section 2).

Pure functions from a ``Report`` to the texts of the page; the map and the curve are drawn by
``report_svg``, the HTML by ``report_page``. Every text here is the one the design document
gives, so that a test can hold the page to it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.domain.knowledge import DAY, State
from ukemi.domain.priority import Source

if TYPE_CHECKING:
    from datetime import datetime

    from ukemi.application.report import Report
    from ukemi.domain.knowledge import Estimate
    from ukemi.domain.measurement import Measurement
    from ukemi.domain.priority import Assessment

STATE_LABELS: Final = {
    State.WELL_KNOWN: "Well known",
    State.FRAGILE: "Fragile",
    State.BARELY_KNOWN: "Barely known",
    State.NOBODY_KNOWS: "Nobody knows",
}
# The legend's definition and the reason in "Look here first" say the same thing in the
# same words, so that a reader can match one to the other.
CHANGED_NOT_WRITTEN: Final = "people on the team changed it but none of them wrote enough of it"
LEGEND: Final = (
    "Well known: at least two of its authors are on the team and remember it, or at least 75% "
    "of drill participants pass.",
    "Fragile: only one of its authors is on the team, or its authors are forgetting it, or 50 "
    "to 74% pass.",
    f"Barely known: {CHANGED_NOT_WRITTEN}, or fewer than 50% pass.",
    "Nobody knows: no one on the team wrote or changed it, or no participant passes.",
)
THIN_SPACE: Final = "\N{THIN SPACE}"
HALF: Final = 0.5


@dataclass(frozen=True, slots=True)
class Reason:
    """One module of "Look here first", with its one line of reason."""

    path: str
    text: str


@dataclass(frozen=True, slots=True)
class DrillRow:
    """One row of "Drills by module"."""

    path: str
    exercises: int
    passed: str
    median: str


@dataclass(frozen=True, slots=True)
class ModuleRow:
    """One row of "All modules"."""

    path: str
    state: str
    source: str
    lines: str
    knowers: int
    exercises: int


def count(number: int, singular: str, plural: str | None = None) -> str:
    """``1 module``, ``2 modules``; ``plural`` for irregular nouns (``1 person``, ``2 people``)."""
    return f"{number} {singular if number == 1 else plural or singular + 's'}"


def importers(number: int) -> str:
    """``1 module imports it``, ``2 modules import it``."""
    return f"{count(number, 'module')} {'imports' if number == 1 else 'import'} it"


def thousands(number: int) -> str:
    """``12480`` as ``12 480``, with a thin space."""
    return f"{number:,}".replace(",", THIN_SPACE)


def percent(share: float) -> int:
    """A share as a whole percentage, rounded half up."""
    return math.floor(share * 100 + HALF)


MONTH_NAMES: Final = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip


def long_date(when: datetime) -> str:
    """``11 December 2026``, in English whatever the computer's locale."""
    return f"{when.day} {MONTH_NAMES[when.month - 1]} {when.year}"


def tab_title(report: Report) -> str:
    """The ``<title>`` of the page."""
    return f"{report.name}: who knows the code — Ukemi"


def context_line(report: Report) -> str:
    """The line above the title (2.1)."""
    lines = sum(a.lines for a in report.assessments)
    modules = count(len(report.assessments), "module")
    return f"{report.name} · {modules} · {thousands(lines)} lines of code · {long_date(report.now)}"


def title(report: Report) -> str:
    """The sentence that gives the conclusion: the first rule that applies (2.2)."""
    critical = [a for a in report.assessments if a.critical]
    unknown = [a for a in critical if a.state is State.NOBODY_KNOWS]
    share = percent(report.share)
    fragile = sum(1 for a in report.assessments if a.state is State.FRAGILE)
    if unknown and len(critical) == 1:
        return "Nobody on the current team knows the critical module."
    if unknown:
        return (
            f"Nobody on the current team knows {len(unknown)} of the {len(critical)} "
            "critical modules."
        )
    if share == 0:
        return "None of the code is well known by the current team."
    if report.share < HALF:
        return f"Only {share}% of the code is well known by the current team."
    if fragile:
        verb = "is" if fragile == 1 else "are"
        return f"{share}% of the code is well known, but {count(fragile, 'module')} {verb} fragile."
    return f"{share}% of the code is well known by the current team."


def source_line(report: Report) -> str:
    """Where the states come from, and who the team is (2.3)."""
    if report.drilled_modules == 0:
        source = "Estimated from git history only: no drill has been run on this code yet."
    elif report.measured_modules == 0:
        drilled = count(report.drilled_modules, "module")
        source = (
            f"Estimated from git history: drills ran on {drilled}, none yet with 3 participants."
        )
    else:
        other = len(report.assessments) - report.measured_modules
        measured = count(report.measured_modules, "module")
        source = (
            f"Measured by drills on {measured}, estimated from git history on the other {other}."
        )
    people = count(report.team_size, "person", "people")
    if report.team_from_file:
        return f"{source} Team: {people}, from the team file."
    return f"{source} Team: the {people} who changed this code in the last 12 months."


def tooltip(assessment: Assessment) -> tuple[str, ...]:
    """The lines of a rectangle's tooltip, also its ``aria-label`` (2.4)."""
    origin = "measured by drills" if assessment.source is Source.MEASURED else "estimated from git"
    lines = [
        assessment.path,
        f"{STATE_LABELS[assessment.state]}, {origin}",
        f"{thousands(assessment.lines)} lines · {_authors(assessment.estimate)}",
        _drill_line(assessment),
    ]
    if assessment.critical:
        lines.append("Critical path")
    changes = count(assessment.churn, "change")
    lines.append(f"{importers(assessment.fan_in)} · {changes} in the last 90 days")
    return tuple(lines)


def _authors(estimate: Estimate) -> str:
    """``2 authors on the team``, and how many of them still remember the module."""
    if estimate.knowers == 0:
        return "no author on the team"
    authors = f"{count(estimate.knowers, 'author')} on the team"
    if estimate.remembering == estimate.knowers:
        return authors
    if estimate.remembering == 0:
        return f"{authors}, forgetting it"
    return f"{authors}, {estimate.remembering} remembering it"


def _drill_line(assessment: Assessment) -> str:
    measured = assessment.measurement
    if measured is None:
        return "No drill yet"
    exercises = count(measured.exercises, "exercise")
    if measured.rate is None:
        return f"{exercises}, fewer than 3 participants"
    return f"{measured.passed} of {measured.participants} participants passed · {exercises}"


def reasons(report: Report) -> tuple[Reason, ...]:
    """The modules of "Look here first", each with its reason (2.6)."""
    return tuple(Reason(a.path, _reason(a, report.now)) for a in report.look_first)


def _reason(assessment: Assessment, now: datetime) -> str:
    """The first rule of report-design.md, 2.6, that applies."""
    measured = assessment.measurement
    if assessment.critical and assessment.state is State.NOBODY_KNOWS:
        return "Critical, and nobody on the team knows it."
    if assessment.source is Source.MEASURED and measured is not None:
        return _passing(measured)
    if assessment.state is State.NOBODY_KNOWS:
        return _unknown(assessment)
    if assessment.state is State.BARELY_KNOWN:
        return f"{CHANGED_NOT_WRITTEN[0].upper()}{CHANGED_NOT_WRITTEN[1:]}."
    return _fragile(assessment, now)


def _passing(measured: Measurement) -> str:
    if measured.passed == 0:
        return f"None of the {measured.participants} drill participants passes it."
    return f"Only {measured.passed} of {measured.participants} drill participants pass it."


def _unknown(assessment: Assessment) -> str:
    if assessment.fan_in:
        return f"Nobody on the team knows it; {importers(assessment.fan_in)}."
    return "Nobody on the team knows it."


def _fragile(assessment: Assessment, now: datetime) -> str:
    """Why an estimate is fragile: a single author on the team, or authors forgetting it."""
    estimate = assessment.estimate
    if estimate.knowers > 1 and estimate.remembering:
        return f"Only one of its {estimate.knowers} authors on the team still remembers it."
    if estimate.knowers > 1 and estimate.last_author_change is not None:
        days = int((now - estimate.last_author_change) / DAY)
        return f"None of its {estimate.knowers} authors on the team has changed it in {days} days."
    if assessment.critical:
        return "Critical, and only one person on the team knows it."
    return "Only one person on the team knows it."


NONE: Final = "\N{EN DASH}"
NOTHING_STANDS_OUT: Final = "Nothing stands out: every module is well known."
NO_DRILL: Final = "No drill yet: run ukemi drill new to measure what git can only estimate."


def drill_rows(report: Report) -> tuple[DrillRow, ...]:
    """The rows of "Drills by module", by exercises then path (2.7)."""
    rows = []
    for a in report.assessments:
        measured = a.measurement
        if measured is None:
            continue
        enough = measured.rate is not None
        passed = (
            f"{measured.passed} of {measured.participants}" if enough else "fewer than 3 people"
        )
        median = f"{measured.median_minutes} min" if enough and measured.median_minutes else NONE
        rows.append(DrillRow(a.path, measured.exercises, passed, median))
    return tuple(sorted(rows, key=lambda row: (-row.exercises, row.path)))


def module_rows(report: Report) -> tuple[ModuleRow, ...]:
    """The rows of "All modules", by path (2.9)."""
    return tuple(
        ModuleRow(
            a.path,
            STATE_LABELS[a.state],
            a.source.value,
            thousands(a.lines),
            a.estimate.knowers,
            a.measurement.exercises if a.measurement else 0,
        )
        for a in report.assessments
    )


def explanation(report: Report, version: str) -> tuple[str, ...]:
    """The paragraphs of "How to read this report" (2.10)."""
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
        "Estimated states come from git history: the current team members who are authors of a "
        "module (Avelino et al., 2016), and whether they remember it, with a half-life of 45 "
        "days since their last change that grows with repeated changes. Forgetting lowers an "
        "estimate by one step at most: only drills can show that nobody knows code that someone "
        "on the team wrote. Changes written by AI agents count for nobody. Measured states come "
        "from drills, fade the same way, and replace the estimate once at least 3 people have "
        "done an exercise on the module. The report shows counts only: no names, no e-mails.",
        *trailers,
        f"Generated by Ukemi {version} on {long_date(report.now)}. Everything was computed on "
        "this computer from the repository; this file makes no network request.",
    )
