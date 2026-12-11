"""The architecture map as numbers for SVG (report-design.md, 6.2).

The layout comes from domain/archmap_layout.py and the texts from report_view_map.py; this
module places the bands, the boxes and their lines in units of the map's `viewBox`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.application.report_view_map import area_boxes, category_boxes
from ukemi.domain.archmap_layout import BOX_HEIGHT, BOX_WIDTH, COLUMN_GAP, layout

if TYPE_CHECKING:
    from collections.abc import Mapping

    from ukemi.application.report_areas import AreaLayer
    from ukemi.application.report_view_map import AreaBox, CategoryBox
    from ukemi.domain.archmap_layout import Box

MARGIN: Final = COLUMN_GAP / 2
NAME_CHARACTERS: Final = 17  # what fits beside the ball at 15 px, weight 700
LINE_CHARACTERS: Final = 24  # at 13 px
ELLIPSIS: Final = "\N{HORIZONTAL ELLIPSIS}"


@dataclass(frozen=True, slots=True)
class Band:
    """A column band behind the boxes, with its title."""

    x: float
    width: float
    title: str
    shaded: bool


@dataclass(frozen=True, slots=True)
class PlacedArea:
    """An area's box and where it sits."""

    box: AreaBox
    x: float
    y: float
    name: str  # shortened to fit; the full name is in the label
    path: str


@dataclass(frozen=True, slots=True)
class PlacedCategory:
    """A category's box and where it sits."""

    box: CategoryBox
    x: float
    y: float
    libraries: str


@dataclass(frozen=True, slots=True)
class Line:
    """An edge: its points, and whether it lies on a path from an entry point."""

    points: str
    dark: bool


@dataclass(frozen=True, slots=True)
class MapDrawing:
    """Everything the map's `<svg>` draws."""

    left: float
    width: float
    height: float
    box_width: float
    box_height: float
    bands: tuple[Band, ...]
    areas: tuple[PlacedArea, ...]
    categories: tuple[PlacedCategory, ...]
    edges: tuple[Line, ...]


def fit(text: str, characters: int) -> str:
    """The text, cut with an ellipsis when it would overflow its box."""
    return text if len(text) <= characters else text[: characters - 1].rstrip() + ELLIPSIS


def map_drawing(layer: AreaLayer) -> MapDrawing | None:
    """The drawing of the layer's map; None when it draws no area."""
    graph = layer.map
    if not graph.areas:
        return None
    entry = frozenset(r.area.key for r in layer.areas if r.entry_kinds)
    placed = layout(graph, entry)
    boxes = placed.boxes
    areas = tuple(
        PlacedArea(
            box,
            boxes[box.key].x,
            boxes[box.key].y,
            fit(box.name, NAME_CHARACTERS),
            fit(box.path, LINE_CHARACTERS),
        )
        for box in area_boxes(layer)
    )
    categories = tuple(
        PlacedCategory(
            box, boxes[box.label].x, boxes[box.label].y, fit(box.libraries, LINE_CHARACTERS)
        )
        for box in category_boxes(layer)
    )
    edges = tuple(
        Line(" ".join(f"{x:g},{y:g}" for x, y in edge.points), edge.dark) for edge in placed.edges
    )
    return MapDrawing(
        -MARGIN,
        placed.width + 2 * MARGIN,
        placed.height,
        BOX_WIDTH,
        BOX_HEIGHT,
        _bands(layer, placed.boxes, entry),
        areas,
        categories,
        edges,
    )


def _bands(layer: AreaLayer, boxes: Mapping[str, Box], entry: frozenset[str]) -> tuple[Band, ...]:
    """`Entry points` when column 0 holds entry areas, `Inside your code`, then `Outside`."""
    graph = layer.map
    area_columns = sorted({boxes[key].column for key in graph.areas})
    entry_band = any(boxes[key].column == 0 and key in entry for key in graph.areas)
    inner = [c for c in area_columns if c > 0 or not entry_band]
    bands = []
    if entry_band:
        bands.append(_band(0, 0, "Entry points", shaded=True))
    if inner:
        bands.append(_band(inner[0], inner[-1], "Inside your code", shaded=False))
    if graph.categories:
        last = boxes[graph.categories[0]].column
        bands.append(_band(last, last, "Outside", shaded=True))
    return tuple(bands)


def _band(first: int, last: int, title: str, *, shaded: bool) -> Band:
    step = BOX_WIDTH + COLUMN_GAP
    width = (last - first) * step + BOX_WIDTH + 2 * MARGIN
    return Band(first * step - MARGIN, width, title, shaded)
