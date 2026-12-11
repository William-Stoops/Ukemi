"""The map and the curve of the report page, as numbers for SVG (report-design.md, 2.4, 2.8).

Geometry only: the treemap comes from ``domain.treemap``, the HTML from ``report_page``.
Coordinates are in the units of each SVG's ``viewBox``; the page scales them to its width.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.application.report_text import MONTH_NAMES, months_ago, percent
from ukemi.application.report_view import NONE, tooltip
from ukemi.domain.knowledge import State
from ukemi.domain.priority import Source
from ukemi.domain.treemap import squarify

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from ukemi.application.report_view_file import Bar
    from ukemi.domain.priority import Assessment
    from ukemi.domain.treemap import Rect

WIDE: Final = (1000.0, 625.0)
TALL: Final = (400.0, 540.0)
INK: Final = "#0b1f3a"
WHITE: Final = "#ffffff"
FILLS: Final = {
    State.WELL_KNOWN: "#0e3d7e",
    State.FRAGILE: "#257de0",
    State.BARELY_KNOWN: "#84b9f3",
    State.NOBODY_KNOWS: WHITE,
}
_DARK: Final = frozenset({State.WELL_KNOWN, State.FRAGILE})
_GAP: Final = 1.0  # each side: rectangles are 2 units apart
LABEL_SIZE: Final = 14.0
LABEL_BAND: Final = 24.0  # the solid band under a label, so that hatching never crosses it
_CHARACTER: Final = 7.9  # average advance of the label text at its size and weight
_LABEL_PADDING: Final = 16.0
MONTHS: Final = tuple(name[:3] for name in MONTH_NAMES)
CURVE_WIDE: Final = (1000.0, 220.0)
CURVE_NARROW: Final = (400.0, 300.0)
_MARGINS: Final = (52.0, 60.0, 16.0, 36.0)  # left, right, top, bottom
_NARROW_EVERY: Final = 3  # a narrow curve names every third month, ending with the last


@dataclass(frozen=True, slots=True)
class Cell:
    """One module on the map."""

    x: float
    y: float
    width: float
    height: float
    fill: str
    dotted: bool
    hatch: str | None  # the pattern for "estimated", on ink or on white
    critical: bool
    label: str | None
    label_color: str
    label_width: float
    tip: tuple[str, ...]

    @property
    def tip_text(self) -> str:
        """The tooltip, one line per line, for the page's script."""
        return "\n".join(self.tip)

    @property
    def aria_label(self) -> str:
        """The same lines as one label for assistive technologies."""
        return ". ".join(self.tip)


@dataclass(frozen=True, slots=True)
class MapView:
    """One layout of the map."""

    width: float
    height: float
    cells: tuple[Cell, ...]


@dataclass(frozen=True, slots=True)
class CurvePoint:
    """One month of the curve; ``y`` is None before the first commit."""

    x: float
    y: float | None
    month: str
    value: str
    named: bool  # whether the axis names this month


@dataclass(frozen=True, slots=True)
class CurveView:
    """The curve of well-known code, month by month."""

    width: float
    height: float
    left: float
    right: float
    points: tuple[CurvePoint, ...]
    line: str  # the polyline's points
    rules: tuple[tuple[float, str], ...]  # y and label of 0%, 50%, 100%


def map_view(assessments: Sequence[Assessment], size: tuple[float, float]) -> MapView:
    """Lay the modules out, the largest first, sized by their lines of code."""
    ordered = sorted(assessments, key=lambda a: (-a.lines, a.path))
    width, height = size
    rects = squarify([a.lines for a in ordered], width, height) if ordered else ()
    cells = tuple(_cell(a, rect) for a, rect in zip(ordered, rects, strict=True))
    return MapView(width, height, cells)


def _cell(assessment: Assessment, rect: Rect) -> Cell:
    width = max(0.0, rect.width - 2 * _GAP)
    height = max(0.0, rect.height - 2 * _GAP)
    state = assessment.state
    name = assessment.path.rsplit("/", 1)[-1]
    label_width = len(name) * _CHARACTER + _LABEL_PADDING
    fits = label_width <= width and height >= LABEL_BAND
    estimated = assessment.source is Source.ESTIMATED
    return Cell(
        x=rect.x + _GAP,
        y=rect.y + _GAP,
        width=width,
        height=height,
        fill=FILLS[state],
        dotted=state is State.NOBODY_KNOWS,
        hatch=("hatch-on-white" if state is State.NOBODY_KNOWS else "hatch-on-ink")
        if estimated
        else None,
        critical=assessment.critical,
        label=name if fits else None,
        label_color=WHITE if state in _DARK else INK,
        label_width=label_width,
        tip=tooltip(assessment),
    )


def curve_view(
    months: Sequence[tuple[datetime, float | None]], size: tuple[float, float]
) -> CurveView:
    """Twelve points from the oldest month, a line through those with a value."""
    width, height = size
    every = 1 if size == CURVE_WIDE else _NARROW_EVERY
    left, right, top, bottom = _MARGINS
    span = (width - left - right) / max(1, len(months) - 1)
    plot = height - top - bottom
    points = tuple(
        CurvePoint(
            x=left + index * span,
            y=None if share is None else top + (1 - share) * plot,
            month=MONTHS[when.month - 1],
            value=NONE if share is None else f"{percent(share)}%",
            named=(len(months) - 1 - index) % every == 0,
        )
        for index, (when, share) in enumerate(months)
    )
    line = " ".join(f"{p.x:.2f},{p.y:.2f}" for p in points if p.y is not None)
    rules = tuple((top + (1 - level) * plot, f"{percent(level)}%") for level in (0.0, 0.5, 1.0))
    return CurveView(width, height, left, right, points, line, rules)


# The components of version 2 (report-design.md, 8.3). Sizes are SVG attributes, never styles.

PALETTE: Final = {
    "INK": "#14213d",
    "SUB": "#4b5870",
    "RULE": "#dfe4ec",
    "PANEL": "#f4f6fa",
    "LINE": "#9aa4b2",
    "BORDER": "#c2c9d4",
    "BLUE": "#1f5fd1",
    "AMBER": "#f5b301",
    "AMBER_STROKE": "#b07d00",
    "ORANGE": "#e8590c",
    "RED": "#c81e5a",
    "AGENT": "#7a8699",
    "WHITE": "#ffffff",
}
HATCH_TINTS: Final = ("#c9dafa", "#fde7a6", "#c98f00", "#fbd3bd", "#f6cddc", "#e6e9ef")
STATE_FILL: Final = {
    State.WELL_KNOWN: PALETTE["BLUE"],
    State.FRAGILE: PALETTE["AMBER"],
    State.BARELY_KNOWN: PALETTE["ORANGE"],
    State.NOBODY_KNOWS: PALETTE["RED"],
}
STATE_STROKE: Final = STATE_FILL | {State.FRAGILE: PALETTE["AMBER_STROKE"]}
HATCHES: Final = {  # tint and stroke of each state's hatching
    State.WELL_KNOWN: ("#c9dafa", PALETTE["BLUE"]),
    State.FRAGILE: ("#fde7a6", "#c98f00"),
    State.BARELY_KNOWN: ("#fbd3bd", PALETTE["ORANGE"]),
    State.NOBODY_KNOWS: ("#f6cddc", PALETTE["RED"]),
}
GREY_HATCH: Final = ("#e6e9ef", PALETTE["LINE"])
STATE_ORDER: Final = (State.WELL_KNOWN, State.FRAGILE, State.BARELY_KNOWN, State.NOBODY_KNOWS)
STATE_KEYS: Final = {
    State.WELL_KNOWN: "well",
    State.FRAGILE: "fragile",
    State.BARELY_KNOWN: "barely",
    State.NOBODY_KNOWS: "nobody",
}
GAP: Final = 2.0  # between the segments of a bar, and between people and agents
BAR_WIDTH: Final = 140.0
AI_WIDTH: Final = 96.0


@dataclass(frozen=True, slots=True)
class Ball:
    """A Harvey ball of ``size``: its outline, and the sector, disc or slash inside."""

    id: str
    size: int
    centre: float
    radius: float
    stroke: str
    fill: str
    dashed: bool
    disc: bool
    sector: str | None
    slash: tuple[float, float, float, float] | None


def ball(state: State, *, measured: bool, size: int) -> Ball:
    """The ball of a state; an estimated one has the same shape in LINE, dashed."""
    c = size / 2
    r = c - 1.5
    colour = STATE_STROKE[state] if measured else PALETTE["LINE"]
    fill = STATE_FILL[state] if measured else PALETTE["LINE"]
    sector = None
    if state is State.FRAGILE:  # noon to six o'clock, clockwise
        sector = f"M{c:g} {c - r:g}A{r:g} {r:g} 0 0 1 {c:g} {c + r:g}Z"
    elif state is State.BARELY_KNOWN:  # noon to three o'clock
        sector = f"M{c:g} {c:g}L{c:g} {c - r:g}A{r:g} {r:g} 0 0 1 {c + r:g} {c:g}Z"
    slash = None
    if state is State.NOBODY_KNOWS:
        d = round(0.6 * r, 2)
        slash = (c - d, c + d, c + d, c - d)
    return Ball(
        f"hb-{STATE_KEYS[state]}-{'m' if measured else 'e'}-{size}", size, c, r, colour, fill,
        not measured, state is State.WELL_KNOWN, sector, slash,
    )  # fmt: skip


def balls() -> tuple[Ball, ...]:
    """Every ball the page may use, defined once as a symbol."""
    return tuple(
        ball(state, measured=measured, size=size)
        for size in (16, 14)
        for measured in (True, False)
        for state in STATE_ORDER
    )


@dataclass(frozen=True, slots=True)
class Figure:
    """A person of width ``width``: its head and body (8.3)."""

    id: str
    width: int
    height: int
    head: tuple[float, float, float]
    body: str


def figure(width: int) -> Figure:
    """The figure of width ``w`` and height ``round(1.25 w)``."""
    h = round(1.25 * width)
    left, right, shoulders = 0.18 * width, 0.82 * width, 0.52 * h
    body = f"M{left:g} {h - 1}C{left:g} {shoulders:g} {right:g} {shoulders:g} {right:g} {h - 1}Z"
    head = (width / 2, round(0.2 * h, 2), round(0.19 * width, 2))
    return Figure(f"fig-{width}", width, h, head, body)


@dataclass(frozen=True, slots=True)
class Segment:
    """A part of a bar by state: where it starts, how wide, and whether it is measured."""

    x: float
    width: float
    state: State
    measured: bool


def state_bar(
    parts: Sequence[tuple[State, Source, int]], width: float = BAR_WIDTH
) -> tuple[Segment, ...]:
    """The lines per state and source as segments of a bar, 2 px apart."""
    total = sum(lines for _, _, lines in parts)
    if not total:
        return ()
    room = width - GAP * (len(parts) - 1)
    segments, x = [], 0.0
    for state, source, lines in parts:
        size = round(room * lines / total, 2)
        segments.append(Segment(round(x, 2), size, state, source is Source.MEASURED))
        x += size + GAP
    return tuple(segments)


def ai_bar(share: float, width: float = AI_WIDTH) -> tuple[float, float, float]:
    """People's width, then the x and the width of agents' part, 2 px apart."""
    if share <= 0:
        return width, width, 0.0
    if share >= 1:
        return 0.0, 0.0, width
    agents = round((width - GAP) * share, 2)
    people = round(width - GAP - agents, 2)
    return people, round(people + GAP, 2), agents


@dataclass(frozen=True, slots=True)
class ChartBar:
    """One month of a file's chart: people at the bottom, agents above, the total on top."""

    x: float
    people_y: float
    people_height: float
    agents_y: float
    agents_height: float
    total_y: float
    month: str
    total: str


@dataclass(frozen=True, slots=True)
class MonthChart:
    """`Lines changed each month` (7.2), in units of its `viewBox`."""

    width: float
    height: float
    base: float
    bar_width: float
    bars: tuple[ChartBar, ...]


CHART: Final = (360.0, 190.0)
_CHART_TOP: Final = 24.0  # room for the totals
_CHART_BOTTOM: Final = 26.0  # room for the months
_CHART_BAR: Final = 34.0


def month_chart(bars: Sequence[Bar], size: tuple[float, float] = CHART) -> MonthChart:
    """Six stacked bars scaled to the busiest month; a month without change has none."""
    width, height = size
    base = height - _CHART_BOTTOM
    plot = base - _CHART_TOP - GAP  # the gap between people and agents fits within the plot
    busiest = max((b.people + b.agents for b in bars), default=0) or 1
    step = width / max(1, len(bars))
    drawn = []
    for index, b in enumerate(bars):
        people = plot * b.people / busiest
        agents = plot * b.agents / busiest
        gap = GAP if people and agents else 0.0
        top = base - people - gap - agents
        drawn.append(
            ChartBar(
                x=round(index * step + (step - _CHART_BAR) / 2, 2),
                people_y=round(base - people, 2),
                people_height=round(people, 2),
                agents_y=round(top, 2),
                agents_height=round(agents, 2),
                total_y=round(top - 6, 2),
                month=b.month,
                total=b.total,
            )
        )
    return MonthChart(width, height, base, _CHART_BAR, tuple(drawn))


@dataclass(frozen=True, slots=True)
class Dot:
    """A numbered drill on the timeline; dots that would touch go one row up."""

    x: float
    y: float
    number: int


@dataclass(frozen=True, slots=True)
class TimelineView:
    """`Drills on {area}` (5.2): the last 6 months, monthly ticks and neutral dots."""

    width: float
    height: float
    axis: float
    left: float
    right: float
    ticks: tuple[tuple[float, str], ...]
    dots: tuple[Dot, ...]


TIMELINE: Final = (520.0, 96.0)
DOT_RADIUS: Final = 11.0
_TIMELINE_PAD: Final = 16.0
_ROW: Final = 26.0


def timeline_view(
    days: Sequence[datetime], now: datetime, months: int, size: tuple[float, float] = TIMELINE
) -> TimelineView:
    """Place each drill's day between the first day ``months`` ago and ``now``."""
    width, height = size
    start = months_ago(now, months)
    left, right = _TIMELINE_PAD, width - _TIMELINE_PAD
    axis = height - 30

    def at(when: datetime) -> float:
        return round(left + (right - left) * (when - start) / (now - start), 2)

    ticks = tuple(
        (at(first), MONTHS[first.month - 1])
        for first in (months_ago(now, k) for k in range(months, -1, -1))
    )
    dots: list[Dot] = []
    for number, when in enumerate(days, start=1):
        x = at(when)
        crowded = dots and x - dots[-1].x < 2 * DOT_RADIUS + 2 and dots[-1].y == axis - _ROW + 6
        y = axis - 2 * _ROW + 6 if crowded else axis - _ROW + 6
        dots.append(Dot(x, y, number))
    return TimelineView(width, height, axis, left, right, ticks, tuple(dots))
