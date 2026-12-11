"""The layout of the architecture map: columns, rows, boxes and orthogonal edges (12.10).

Pure and deterministic. Entry areas take column 0; each other area goes as far right as its
longest chain of imports from there, at most 3 inner columns, and the areas of a cycle share a
column. Rows follow the barycentre of the neighbours in the column before. Outside services
take the last column.

Every edge leaves its source's right side and enters its target's left side, each at a port of
its own: outgoing ports in the upper half of a box, incoming ones in the lower half. Between
two columns each edge runs down a lane of its own, and the gap widens to hold them. An edge that
does not reach the next column travels along a channel between two rows, on a track of its
own, so that no edge crosses a box and two edges toward different targets never share a
segment.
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
LANE: Final = 14.0  # between two tracks of the channel under the last row
MAX_INNER: Final = 3
MARGIN: Final = 25.0  # the gaps left of the first column and right of the last
LANE_STEP: Final = 8.0  # the least distance between two lanes of a gap
TRACK_STEP: Final = 8.0  # between two tracks of a channel between rows
PORT_INSET: Final = 8.0  # from a box's corner and from its middle, where ports may sit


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
    spans: tuple[tuple[float, float], ...]  # each column and its share of the gaps beside it


@dataclass(frozen=True, slots=True)
class _Route:
    """Where an edge runs: its ports, the gaps of its lanes, and its channel's track if any."""

    source: str
    target: str
    start: float  # the y of its port on the source's right side
    end: float  # the y of its port on the target's left side
    gaps: tuple[int, ...]  # gap g lies between columns g and g + 1; -1 is left of column 0
    track: float | None  # the y of its channel's track, when it does not reach the next column


def layout(graph: MapGraph, entry: frozenset[str]) -> Layout:
    """Place the map's areas and categories, then route its edges."""
    columns = _columns(graph, entry)
    if graph.categories:
        last = max(columns.values(), default=-1) + 1
        columns |= dict.fromkeys(graph.categories, last)
    links = list(graph.edges) + list(graph.outside)
    rows = _rows(columns, links)
    count = max(columns.values(), default=-1) + 1
    tops = {node: TOP + row * (BOX_HEIGHT + ROW_GAP) for node, row in rows.items()}
    routes = _routes(links, columns, rows, tops)
    lanes = _lanes(routes, count)
    widths = {
        gap: max(
            MARGIN if gap in {-1, count - 1} else COLUMN_GAP, (len(lanes[gap]) + 1) * LANE_STEP
        )
        for gap in range(-1, count)
    }
    lefts = [widths[-1]]
    for col in range(1, count):
        lefts.append(lefts[-1] + BOX_WIDTH + widths[col - 1])
    boxes = {node: Box(lefts[col], tops[node], col, rows[node]) for node, col in columns.items()}
    floor = max((box.bottom for box in boxes.values()), default=TOP)
    under = [r.track for r in routes if r.track is not None and r.track > floor]
    height = max([floor + LANE, *(track + LANE for track in under)])
    width = (lefts[-1] + BOX_WIDTH + widths[count - 1]) if count else 2 * MARGIN
    lane_x = {
        (gap, index): (lefts[gap] + BOX_WIDTH if gap >= 0 else 0.0)
        + widths[gap] * (position + 1) / (len(members) + 1)
        for gap, members in lanes.items()
        for position, index in enumerate(members)
    }
    edges = tuple(
        Edge(r.source, r.target, _points(r, i, boxes, lane_x), (r.source, r.target) in graph.dark)
        for i, r in enumerate(routes)
    )

    def share(gap: int) -> float:  # the outer gaps belong to their column alone
        return widths[gap] if gap in {-1, count - 1} else widths[gap] / 2

    spans = tuple(
        (lefts[col] - share(col - 1), lefts[col] + BOX_WIDTH + share(col)) for col in range(count)
    )
    return Layout(width, height, boxes, edges, spans)


def _routes(
    links: Sequence[tuple[str, str]],
    columns: Mapping[str, int],
    rows: Mapping[str, int],
    tops: Mapping[str, float],
) -> list[_Route]:
    """Each edge's ports, gaps and track; ports follow the other end's row to limit crossings."""
    outgoing = _ports(links, 0, rows, columns)
    incoming = _ports(links, 1, rows, columns)
    half = BOX_HEIGHT / 2
    tracks: dict[int, int] = {}  # used tracks per channel; channel r lies under row r
    deepest = max(rows.values(), default=0)
    routes = []
    for link in links:
        source, target = link
        start = tops[source] + _spread(*outgoing[link], PORT_INSET, half - PORT_INSET / 2)
        end = tops[target] + half + _spread(*incoming[link], PORT_INSET / 2, half - PORT_INSET)
        if columns[target] == columns[source] + 1:
            routes.append(_Route(source, target, start, end, (columns[source],), None))
            continue
        channel = _channel((start + end) / 2, tracks, deepest)
        tracks[channel] = tracks.get(channel, 0) + 1
        below = TOP + channel * (BOX_HEIGHT + ROW_GAP) + BOX_HEIGHT
        step = LANE if channel == deepest else TRACK_STEP
        gaps = (columns[source], columns[target] - 1)
        routes.append(_Route(source, target, start, end, gaps, below + step * tracks[channel]))
    return routes


def _ports(
    links: Sequence[tuple[str, str]], end: int, rows: Mapping[str, int], columns: Mapping[str, int]
) -> dict[tuple[str, str], tuple[int, int]]:
    """For each link, its rank among the links of the same box at that end, and their number."""
    by_box: dict[str, list[tuple[str, str]]] = {}
    for link in links:
        by_box.setdefault(link[end], []).append(link)
    ranks = {}
    for members in by_box.values():
        ordered = sorted(
            members, key=lambda other: (rows[other[1 - end]], columns[other[1 - end]], other)
        )
        for rank, link in enumerate(ordered):
            ranks[link] = (rank, len(ordered))
    return ranks


def _spread(rank: int, count: int, low: float, high: float) -> float:
    """The rank-th of ``count`` points spread evenly between ``low`` and ``high``."""
    return low + (high - low) * (rank + 1) / (count + 1)


def _channel(middle: float, tracks: Mapping[int, int], deepest: int) -> int:
    """The channel under a row nearest ``middle`` with a free track; the last one never fills."""
    capacity = int((ROW_GAP - TRACK_STEP) // TRACK_STEP)

    def distance(channel: int) -> float:
        return abs(TOP + channel * (BOX_HEIGHT + ROW_GAP) + BOX_HEIGHT + ROW_GAP / 2 - middle)

    free = [c for c in range(deepest) if tracks.get(c, 0) < capacity]
    return min([*free, deepest], key=lambda c: (distance(c), c))


def _lanes(routes: Sequence[_Route], count: int) -> dict[int, list[int]]:
    """The routes of each gap, in the order of their lanes from left to right."""
    lanes: dict[int, list[int]] = {gap: [] for gap in range(-1, count)}
    for index, route in enumerate(routes):
        for gap in route.gaps:
            lanes[gap].append(index)
    for members in lanes.values():
        members.sort(key=lambda i: (routes[i].start, routes[i].end, i))
    return lanes


def _points(
    route: _Route, index: int, boxes: Mapping[str, Box], lane_x: Mapping[tuple[int, int], float]
) -> tuple[tuple[float, float], ...]:
    source, target = boxes[route.source], boxes[route.target]
    first = lane_x[(route.gaps[0], index)]
    if route.track is None:
        return (
            (source.right, route.start), (first, route.start),
            (first, route.end), (target.x, route.end),
        )  # fmt: skip
    second = lane_x[(route.gaps[1], index)]
    return (
        (source.right, route.start), (first, route.start), (first, route.track),
        (second, route.track), (second, route.end), (target.x, route.end),
    )  # fmt: skip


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
