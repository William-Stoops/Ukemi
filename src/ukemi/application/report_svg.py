"""The map and the curve of the report page, as numbers for SVG (report-design.md, 2.4, 2.8).

Geometry only: the treemap comes from ``domain.treemap``, the HTML from ``report_page``.
Coordinates are in the units of each SVG's ``viewBox``; the page scales them to its width.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.application.report_text import MONTH_NAMES, percent
from ukemi.application.report_view import NONE, tooltip
from ukemi.domain.knowledge import State
from ukemi.domain.priority import Source
from ukemi.domain.treemap import squarify

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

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
