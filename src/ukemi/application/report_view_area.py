"""What an area's view says (report-design.md, section 5), tested without HTML."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.application.report_text import both, count, long_date, percent, short_date, thousands
from ukemi.application.report_view_tables import RISK, STATE_LABELS, module_slug
from ukemi.domain.continuity import MORE_THAN_THREE, Verdict
from ukemi.domain.priority import Source
from ukemi.domain.signals import EntryKind
from ukemi.domain.suggestion import Signal, Status

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from ukemi.application.report_areas import AreaLayer, AreaReport
    from ukemi.domain.areas import Area
    from ukemi.domain.priority import Assessment

MAX_FIGURES: Final = 12
MAX_DRILLS: Final = 6
MAX_FILES: Final = 12
KINDS: Final = {
    EntryKind.HTTP: "HTTP routes",
    EntryKind.WORKER: "workers",
    EntryKind.CLI: "command line",
}


@dataclass(frozen=True, slots=True)
class Band:
    """The left block of the drill band (5.2)."""

    heading: str
    filled: int
    empty: int
    more: int
    caption: str | None


@dataclass(frozen=True, slots=True)
class Drill:
    """One numbered drill of the timeline: its date, exercise and number of people only."""

    number: int
    day: datetime
    label: str


@dataclass(frozen=True, slots=True)
class FileRow:
    """A row of the area's table of files (5.4)."""

    path: str
    slug: str
    state: str
    measured: bool
    authors: int
    ai_share: float | None
    ai: str
    last_change: str
    imported_by: int
    lines: str


def title(report: AreaReport) -> str:
    """The area's `<h1>` (5.1)."""
    c, name = report.continuity, report.area.in_sentence
    if c.measured and c.verdict is Verdict.NOBODY:
        return f"Nobody has proven they can work on {name}."
    if c.measured and c.verdict is Verdict.ONE:
        return f"One person has proven they can work on {name}."
    if c.measured:
        return f"{c.proven} people have proven they can work on {name}."
    if c.key_authors == 0:
        return f"No drill result on {name} yet, and no key author of it is on the team."
    if c.key_authors >= MORE_THAN_THREE:
        return f"No drill result on {name} yet. Git counts more than 3 key authors on the team."
    authors = "one key author" if c.key_authors == 1 else f"{c.key_authors} key authors"
    return f"No drill result on {name} yet. Git counts {authors} on the team."


def subtitle(report: AreaReport) -> str:
    """The sentences that apply, in the design's order (5.1)."""
    figures, sentences = report.figures, []
    if figures.former_authors and report.continuity.key_authors == 0 and figures.former_last_change:
        sentences.append(
            "None of its main authors is on the team any more; the last one changed it on "
            f"{long_date(figures.former_last_change)}."
        )
    elif figures.former_authors:
        sentences.append(
            f"{figures.former_authors} of its {figures.main_authors} main authors are no longer "
            "on the team."
        )
    if figures.ai_share is not None and percent(figures.ai_share) >= 1:
        sentences.append(
            f"AI agents wrote {percent(figures.ai_share)}% of the lines added "
            "in the last 12 months."
        )
    if report.fixes_90:
        landed = (
            "1 fix or revert" if report.fixes_90 == 1 else f"{report.fixes_90} fixes or reverts"
        )
        sentences.append(f"{landed} landed in the last 90 days.")
    if report.status is Status.CONFIRMED:
        sentences.append("It is marked as must-not-fail in .ukemi.yml.")
    elif report.status is Status.SUGGESTED:
        sentences.append("Ukemi suggests it must not fail.")
    return " ".join(sentences)


def band(report: AreaReport) -> Band:
    """Proven people over 90 days, or why there is no count yet (5.2)."""
    c, name = report.continuity, report.area.in_sentence
    if c.measured and c.proven is not None:
        shown = min(c.tried, MAX_FIGURES)
        filled = min(c.proven, shown)
        return Band(
            f"{c.proven} of {c.tried} passed", filled, shown - filled, c.tried - shown,
            f"The people who took a drill on {name} in the last 90 days.",
        )  # fmt: skip
    if c.tried:
        caption = "Results stay hidden until 3 people have taken a drill here."
        return Band("Fewer than 3 drilled", 0, 0, 0, caption)
    return Band("No drill yet", 0, 0, 0, None)


def timeline(report: AreaReport, layer: AreaLayer, now: datetime) -> tuple[Drill, ...]:
    """The drills of the last 6 months on the area, the 6 most recent, numbered (5.2)."""
    members = set(report.area.modules)
    since = _months_ago(now, 6)
    first: dict[str, datetime] = {}
    titles: dict[str, str] = {}
    people: dict[str, set[str]] = {}
    for attempt in layer.attempts:
        if attempt.module in members and since <= attempt.judged_at <= now:
            first[attempt.exercise] = min(
                first.get(attempt.exercise, attempt.judged_at), attempt.judged_at
            )
            titles[attempt.exercise] = attempt.title or "Drill"
            people.setdefault(attempt.exercise, set()).add(attempt.person)
    recent = sorted(first, key=lambda e: (first[e], e))[-MAX_DRILLS:]
    return tuple(
        Drill(
            i,
            first[e],
            f"{short_date(first[e], now)}, {titles[e]}, "
            f"{count(len(people[e]), 'person', 'people')}",
        )
        for i, e in enumerate(recent, start=1)
    )


def _months_ago(now: datetime, months: int) -> datetime:
    year, month = now.year, now.month - months
    while month < 1:
        year, month = year - 1, month + 12
    return now.replace(year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0)


def next_steps(report: AreaReport) -> tuple[tuple[str, str], ...]:
    """The rows of `Next steps`: one for the CTO, one for the drills (5.3)."""
    c, area = report.continuity, report.area
    you = None
    if (c.measured and c.verdict is Verdict.NOBODY) or c.key_authors == 0:
        you = (
            f"Plan a walkthrough of {area.display_path} with the team. Drills measure what people "
            "know; they cannot replace authors who left."
        )
    elif c.verdict is Verdict.ONE:
        you = f"Give the next change in {area.in_sentence} to someone else."
    elif c.measured:
        you = f"Nothing to do: {c.proven} people have proven they can work on it."
    elif report.status is Status.SUGGESTED:
        you = "Confirm or dismiss it on the architecture map."
    if report.status is Status.CONFIRMED:
        drill = "Its files weigh three times more when ukemi drill new picks the code."
    else:
        drill = (
            f"Add {quoted(area.globs)} to critical_paths if it must not fail: drills will pick it "
            "more often."
        )
    return (*((("You", you),) if you else ()), ("Drill", drill))


def within(area: Area, path: str) -> str:
    """The path below the area's folder, or the file's name when the area is one file."""
    if area.key.endswith("/") and path.startswith(area.key):
        return path[len(area.key) :]
    if not area.key:
        return path
    return path.rsplit("/", 1)[-1]


def entry_kinds(kinds: frozenset[EntryKind]) -> str:
    """The kinds of entry point in a sentence, HTTP routes first."""
    return both([label for kind, label in KINDS.items() if kind in kinds])


def quoted(globs: tuple[str, ...]) -> str:
    """`{glob}` in a sentence: each glob quoted, separated by commas."""
    return ", ".join(f'"{glob}"' for glob in globs)


def why(report: AreaReport) -> tuple[str, tuple[tuple[str, str], ...]]:
    """The right column's heading and its blocks (5.3)."""
    name, figures = report.area.in_sentence, report.figures
    blocks = []
    if Signal.MANY_DEPENDENTS in report.signals:
        blocks.append(
            ("Many files depend on it", f"{figures.dependents} files outside {name} import it.")
        )
    if Signal.BREAKS_OFTEN in report.signals:
        blocks.append((
            "It changes and breaks often",
            f"{report.fixes_90} fixes or reverts and {figures.churn_90} changes "
            "in the last 90 days.",
        ))  # fmt: skip
    if Signal.OUTSIDE in report.signals:
        labels = both([label for label, _ in report.touched])
        libraries = ", ".join(lib for _, libs in report.touched for lib in libs)
        blocks.append(("It touches the outside", f"It calls {labels} ({libraries})."))
    if Signal.REQUESTS in report.signals:
        text = (
            f"An entry point is in it ({entry_kinds(report.entry_kinds)})."
            if report.entry_kinds
            else "A file with an entry point imports it."
        )
        blocks.append(("It handles requests", text))
    if blocks:
        return "Why it must not fail", tuple(blocks)
    if report.status is Status.CONFIRMED:
        return "Why it must not fail", (
            ("Marked in .ukemi.yml", "You listed it in critical_paths."),
        )
    return "Where it sits", (
        ("Where it sits", f"{figures.dependents} files outside {name} import it."),
    )


def files(
    report: AreaReport, layer: AreaLayer, assessments: Mapping[str, Assessment], now: datetime
) -> tuple[str, tuple[FileRow, ...], int]:
    """The subtitle, the 12 least known files, and how many files the area has (5.4)."""
    modules = [assessments[m] for m in report.area.modules if m in assessments]
    ranked = sorted(modules, key=lambda a: (RISK[a.state], -a.lines, a.path))
    total = len(ranked)
    subtitle_text = (
        "The least known first."
        if total <= MAX_FILES
        else f"The {MAX_FILES} least known of {total}."
    )
    return subtitle_text, tuple(_file(a, report, layer, now) for a in ranked[:MAX_FILES]), total


def _file(a: Assessment, report: AreaReport, layer: AreaLayer, now: datetime) -> FileRow:
    facts = layer.modules.get(a.path)
    if facts is None or facts.last_human is None:
        last = "No change by a person"
    else:
        last = short_date(facts.last_human, now) + (
            "" if facts.last_by_team else ", not on the team"
        )
    share = facts.ai_share if facts else None
    return FileRow(
        within(report.area, a.path), module_slug(a.path), STATE_LABELS[a.state],
        a.source is Source.MEASURED, a.estimate.knowers, share,
        "" if share is None else f"{percent(share)}%", last, a.fan_in, thousands(a.lines),
    )  # fmt: skip
