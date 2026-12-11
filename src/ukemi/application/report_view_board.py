"""The overview's dashboard, figures, "Needs you" and "Last 30 days" (report-design.md, 4.2, 4.3).

Pure texts from the area layer. Counts of passes appear only for an area measured from 3
people (knowledge-model.md, section 9); a drill shows its number of people only (Q-36).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.application.report_text import both, count, percent, short_date
from ukemi.application.report_view_overview import noun
from ukemi.domain.continuity import HOLDS_AT, MORE_THAN_THREE, Verdict
from ukemi.domain.suggestion import Status

if TYPE_CHECKING:
    from datetime import datetime

    from ukemi.application.report_areas import AreaLayer, AreaReport

MAX_COLUMNS: Final = 8
MAX_FIGURES: Final = 5
MAX_NEEDS: Final = 3
MINUTES_PER_HOUR: Final = 60
LABELS: Final = {Verdict.HOLDS: "Holds", Verdict.ONE: "One person", Verdict.NOBODY: "Nobody"}
FIRST_DRILL: Final = "ukemi drill new --for <logins>"


@dataclass(frozen=True, slots=True)
class Column:
    """One area on the dashboard: its figures, label, note and belt."""

    name: str
    slug: str
    label: str
    note: str
    verdict: Verdict
    measured: bool
    filled: int  # figures in the verdict's colour, or grey when estimated
    empty: int  # slots up to 2
    more: int  # the "+{k}" after the figures shown

    @property
    def spoken(self) -> str:
        """The hidden text for screen readers."""
        return f"{self.name}: {self.label}. {self.note}."


@dataclass(frozen=True, slots=True)
class Need:
    """One item of "Needs you"; ``link`` is an area's slug, ``map``, or None."""

    title: str
    link: str | None
    why: str
    todo: str
    code: str | None = None


def heading(layer: AreaLayer) -> str:
    """The dashboard's heading (4.2)."""
    board = layer.dashboard
    if not any(r.continuity.measured for r in board):
        return "Nothing measured yet"
    holding = sum(
        1 for r in board if r.continuity.measured and r.continuity.verdict is Verdict.HOLDS
    )
    if len(board) == 1:
        verb = "would hold" if holding else "would not hold"
        return f"Your critical area {verb} if one person were missing"
    return f"{holding} of {len(board)} {noun(layer)} would hold if one person were missing"


def note(layer: AreaLayer) -> str | None:
    """The note right of the heading."""
    board = layer.dashboard
    estimated = sum(1 for r in board if not r.continuity.measured)
    if estimated == len(board):
        return "Estimated from git history"
    return f"{estimated} not measured yet" if estimated else None


def columns(layer: AreaLayer) -> tuple[tuple[Column, ...], str | None]:
    """The dashboard's columns, 8 at most, and the line that says how many more there are."""
    board = layer.dashboard
    shown = tuple(_column(r) for r in board[:MAX_COLUMNS])
    rest = len(board) - len(shown)
    return shown, f"And {rest} more in the table below." if rest else None


def _column(report: AreaReport) -> Column:
    c = report.continuity
    label = LABELS[c.verdict] + ("" if c.measured else ", probably")
    if c.measured and c.proven is not None:
        filled, note_text = c.proven, f"{c.proven} of {c.tried} passed"
    else:
        filled, note_text = min(c.key_authors, MORE_THAN_THREE - 1), _key_authors(c.key_authors)
    more = 1 if not c.measured and c.key_authors >= MORE_THAN_THREE else 0
    if filled > MAX_FIGURES:
        filled, more = MAX_FIGURES, filled - MAX_FIGURES
    area = report.area
    return Column(
        area.name, area.slug, label, note_text, c.verdict, c.measured,
        filled, max(0, HOLDS_AT - filled), more,
    )  # fmt: skip


def _key_authors(tf: int) -> str:
    if tf >= MORE_THAN_THREE:
        return "More than 3 key authors on the team"
    if tf == 0:
        return "No key author on the team"
    return f"{count(tf, 'key author')} on the team"


def figures(layer: AreaLayer) -> tuple[tuple[str, bool], ...]:
    """The sentence under the dashboard, in parts; the figures are strong (4.2)."""
    drills = layer.drills
    parts: list[tuple[str, bool]] = []
    if drills.people_90 and layer.measured_share is not None:
        share = percent(layer.measured_share)
        parts += [(f"{share}%", True), (" of the critical code is measured as well known", False)]
        if layer.measured_share_t3 is not None and percent(layer.measured_share_t3) != share:
            change = share - percent(layer.measured_share_t3)
            way = "up" if change > 0 else "down"
            parts.append((f", {way} {count(abs(change), 'point')} in 3 months", False))
        parts.append((". ", False))
    if not drills.people_90:
        return (*parts, ("No drill in the last 90 days.", False))
    parts += [
        (count(drills.people_90, "person", "people"), True),
        (" took a drill in the last 90 days", False),
    ]
    if drills.minutes_90 is None:
        return (*parts, (".", False))
    return (*parts, (", ", False), (_time(drills.minutes_90), True), (" in all.", False))


def _time(minutes: int) -> str:
    if minutes < MINUTES_PER_HOUR:
        return count(minutes, "minute")
    return count(round(minutes / MINUTES_PER_HOUR), "hour")


def needs(layer: AreaLayer) -> tuple[Need, ...]:
    """At most 3 decisions Ukemi cannot take, in the order of the design (4.3)."""
    board = layer.dashboard
    found: list[Need] = []
    for r in board:
        c = r.continuity
        if c.measured and c.verdict is Verdict.NOBODY:
            gone = (
                " None of its main authors is on the team any more."
                if c.key_authors == 0 and r.figures.former_authors
                else ""
            )
            found.append(Need(
                r.area.name, r.area.slug,
                f"{c.tried} people took a drill here in the last 90 days and none passed.{gone}",
                f"Plan a walkthrough of {r.area.display_path} with the team, "
                "then run a drill to check it worked.",
            ))  # fmt: skip
    for r in board:
        if r.continuity.measured and r.continuity.verdict is Verdict.ONE:
            found.append(Need(
                r.area.name, r.area.slug, "Only one person has proven they can work on it.",
                f"Give the next change in {r.area.in_sentence} to someone else, then run a drill.",
            ))  # fmt: skip
    suggested = [r.area.in_sentence for r in layer.areas if r.status is Status.SUGGESTED]
    if suggested:
        found.append(Need(
            "Confirm what must not fail", "map",
            f"Ukemi suggests {both(suggested)}, from your imports and history.",
            "Confirm or dismiss on the architecture map.",
        ))  # fmt: skip
    if not any(r.continuity.measured for r in layer.areas):
        found.append(Need(
            "Run a first drill", None,
            "No area has a drill result yet: the board above is an estimate.",
            "Run it in the repository's folder, with 3 people or more. Areas in critical_paths "
            "weigh three times more when Ukemi picks the code.",
            FIRST_DRILL,
        ))  # fmt: skip
    return tuple(found[:MAX_NEEDS])


def last_30_days(layer: AreaLayer, now: datetime) -> tuple[tuple[str, str], ...]:
    """The drills of the last 30 days, the most recent first; their people only (Q-36)."""
    return tuple(
        (short_date(d.day, now), f"Drill on {d.area.in_sentence}: "
         f"{count(d.people, 'person', 'people')} took it.")
        for d in layer.drills.recent
    )  # fmt: skip
