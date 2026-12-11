"""The layout of the architecture map: columns, rows, boxes and orthogonal edges (12.10).

Pure and deterministic. Entry areas take column 0; each other area goes as far right as its
longest chain of imports from there, at most 3 inner columns, and the areas of a cycle share a
column. Rows follow the barycentre of the neighbours in the column before. Outside services
take the last column.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from ukemi.domain.archmap import MapGraph

BOX_WIDTH: Final = 180.0
BOX_HEIGHT: Final = 78.0
COLUMN_GAP: Final = 50.0
ROW_GAP: Final = 52.0
TOP: Final = 40.0
LANE: Final = 14.0  # between two edges that run back to the left under the boxes
MAX_INNER: Final = 3


@dataclass(frozen=True, slots=True)
class Box:
    """A node's rectangle, in units of the map's `viewBox`."""

    x: float
    y: float
    column: int
    row: int

    @property
    def right(self) -> float:
        """The x of its right side."""
        return self.x + BOX_WIDTH

    @property
    def bottom(self) -> float:
        """The y of its bottom side."""
        return self.y + BOX_HEIGHT


@dataclass(frozen=True, slots=True)
class Edge:
    """An orthogonal edge, from a side of its source box to a side of its target box."""

    source: str
    target: str
    points: tuple[tuple[float, float], ...]
    dark: bool


@dataclass(frozen=True, slots=True)
class Layout:
    """The map's size, its boxes by node, and its edges."""

    width: float
    height: float
    boxes: Mapping[str, Box]
    edges: tuple[Edge, ...]


def layout(graph: MapGraph, entry: frozenset[str]) -> Layout:
    """Place the map's areas and categories, then route its edges."""
    columns = _columns(graph, entry)
    if graph.categories:
        last = max(columns.values(), default=-1) + 1
        columns |= dict.fromkeys(graph.categories, last)
    links = list(graph.edges) + list(graph.outside)
    rows = _rows(columns, links)
    boxes = {
        node: Box(
            col * (BOX_WIDTH + COLUMN_GAP),
            TOP + rows[node] * (BOX_HEIGHT + ROW_GAP),
            col,
            rows[node],
        )
        for node, col in columns.items()
    }
    width = max((box.right for box in boxes.values()), default=0.0)
    floor = max((box.bottom for box in boxes.values()), default=TOP)
    edges: list[Edge] = []
    lanes = 0
    for source, target in links:
        a, b = boxes[source], boxes[target]
        points: tuple[tuple[float, float], ...]
        if a.column < b.column:
            gap = b.x - COLUMN_GAP / 2
            points = ((a.right, _mid(a)), (gap, _mid(a)), (gap, _mid(b)), (b.x, _mid(b)))
        elif a.column == b.column:
            upper, lower = (a, b) if a.row < b.row else (b, a)
            x = a.x + BOX_WIDTH / 2
            ends = ((x, upper.bottom), (x, lower.y))
            points = ends if a is upper else ends[::-1]
        else:
            lanes += 1
            lane = floor + lanes * LANE
            points = (
                (a.x + BOX_WIDTH / 2, a.bottom),
                (a.x + BOX_WIDTH / 2, lane),
                (b.x + BOX_WIDTH / 2, lane),
                (b.x + BOX_WIDTH / 2, b.bottom),
            )
        edges.append(Edge(source, target, points, (source, target) in graph.dark))
    return Layout(width, floor + (lanes + 1) * LANE, boxes, tuple(edges))


def _mid(box: Box) -> float:
    return box.y + BOX_HEIGHT / 2


def _columns(graph: MapGraph, entry: frozenset[str]) -> dict[str, int]:
    areas = list(graph.areas)
    imported = {b for _, b in graph.edges}
    first = sorted(set(areas) & entry) or sorted(a for a in areas if a not in imported) or areas[:1]
    reach = {a: _reachable(a, graph.edges) for a in areas}
    component = {a: frozenset({a} | {b for b in reach[a] if a in reach[b]}) for a in areas}
    longest: dict[str, int] = {}
    for area in areas:
        if component[area] & set(first):
            longest[area] = 0
    for _ in areas:  # relax; components move together, so cycles cannot grow without bound
        for a, b in graph.edges:
            if a in longest and component[a] != component[b] and b not in first:
                step = longest[a] + 1
                if step > longest.get(b, -1):
                    for member in component[b]:
                        longest[member] = step
    return {area: min(max(longest.get(area, 1), 0), MAX_INNER) for area in areas}


def _reachable(start: str, edges: Sequence[tuple[str, str]]) -> set[str]:
    seen, stack = {start}, [start]
    while stack:
        node = stack.pop()
        for a, b in edges:
            if a == node and b not in seen:
                seen.add(b)
                stack.append(b)
    return seen - {start}


def _rows(columns: Mapping[str, int], links: Sequence[tuple[str, str]]) -> dict[str, int]:
    """Column 0 by name; each next column by the barycentre of its neighbours before it."""
    rows: dict[str, int] = {}
    for col in range(max(columns.values(), default=-1) + 1):
        members = [node for node, c in columns.items() if c == col]

        def centre(node: str, col: int = col) -> tuple[float, str]:
            near = [
                rows[other]
                for a, b in links
                for other in ((a,) if b == node else (b,) if a == node else ())
                if columns.get(other) == col - 1 and other in rows
            ]
            return (sum(near) / len(near) if near else float("inf"), node)

        for row, node in enumerate(sorted(members, key=centre)):
            rows[node] = row
    return rows
