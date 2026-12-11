"""The architecture map: which areas and services it draws, and the path that matters.

knowledge-model.md, 12.10. The map keeps the areas that must not fail, those Ukemi suggests,
the entry areas that lead to them and the areas directly linked to them, without the shared
libraries everyone imports. It marks, from an entry point, the shortest path to each confirmed
area and that area's links to the outside.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

MAX_AREAS: Final = 14
MAX_CATEGORIES: Final = 4
OTHER_SERVICES: Final = "Other services"


@dataclass(frozen=True, slots=True)
class MapInput:
    """What the map is chosen from; areas by key, categories by label."""

    keys: tuple[str, ...]
    confirmed: frozenset[str]
    suggested: frozenset[str]
    entry: frozenset[str]
    shared: frozenset[str]
    dependents: Mapping[str, int]
    edges: frozenset[tuple[str, str]]  # importer, imported
    touched: Mapping[str, tuple[str, ...]]  # each area's category labels
    catalogue: tuple[str, ...]  # every category label, in the catalogue's order


@dataclass(frozen=True, slots=True)
class MapGraph:
    """The areas and categories drawn, their links, and the dark ones."""

    areas: tuple[str, ...]
    categories: tuple[str, ...]
    edges: tuple[tuple[str, str], ...]  # between drawn areas
    outside: tuple[tuple[str, str], ...]  # area, category label
    dark: frozenset[tuple[str, str]]  # on a path from an entry point, both kinds
    left_out: int  # areas not drawn, shared libraries apart


def map_graph(given: MapInput) -> MapGraph:
    """Choose what the map draws (12.10)."""
    must = given.confirmed | given.suggested
    linked = {a for a, b in given.edges if b in must} | {b for a, b in given.edges if a in must}
    leading = {key for key in given.entry if _reach(key, given.edges) & must}
    wanted = (must | leading | linked) - given.shared
    ranked = sorted(
        wanted,
        key=lambda key: (key not in must, -given.dependents.get(key, 0), key),
    )
    drawn = tuple(sorted(ranked[:MAX_AREAS]))
    inside = frozenset(drawn)
    edges = tuple(sorted((a, b) for a, b in given.edges if a in inside and b in inside))
    labels = _grouped(given, inside)
    outside = tuple(
        sorted({(key, labels[label]) for key in drawn for label in given.touched.get(key, ())})
    )
    dark = _paths(given, inside, edges, outside)
    left_out = len(set(given.keys) - inside - given.shared)
    categories = tuple(
        dict.fromkeys(
            label for _, label in sorted(outside, key=lambda e: _order(given, labels, e[1]))
        )
    )
    return MapGraph(drawn, categories, edges, outside, dark, left_out)


def _reach(start: str, edges: frozenset[tuple[str, str]]) -> set[str]:
    seen, queue = {start}, deque([start])
    while queue:
        node = queue.popleft()
        for a, b in edges:
            if a == node and b not in seen:
                seen.add(b)
                queue.append(b)
    return seen - {start}


def _grouped(given: MapInput, inside: frozenset[str]) -> dict[str, str]:
    """Each touched label, or `Other services` for those past the first 3 when more than 4."""
    used = [
        label for label in given.catalogue if any(label in given.touched.get(k, ()) for k in inside)
    ]
    keep = used if len(used) <= MAX_CATEGORIES else used[: MAX_CATEGORIES - 1]
    return {label: label if label in keep else OTHER_SERVICES for label in used}


def _order(given: MapInput, labels: Mapping[str, str], label: str) -> int:
    positions = [i for i, original in enumerate(given.catalogue) if labels.get(original) == label]
    return min(positions, default=len(given.catalogue))


def _paths(
    given: MapInput,
    inside: frozenset[str],
    edges: Sequence[tuple[str, str]],
    outside: Sequence[tuple[str, str]],
) -> frozenset[tuple[str, str]]:
    """The shortest path from an entry area to each confirmed area, and its outside links."""
    sources = sorted(given.entry & inside)
    if not sources:
        return frozenset()
    dark: set[tuple[str, str]] = set()
    previous: dict[str, str | None] = dict.fromkeys(sources)
    queue = deque(sources)
    while queue:
        node = queue.popleft()
        for a, b in edges:
            if a == node and b not in previous:
                previous[b] = node
                queue.append(b)
    for target in sorted(given.confirmed & inside):
        if target not in previous:
            continue
        node = target
        while (before := previous[node]) is not None:
            dark.add((before, node))
            node = before
        dark.update(edge for edge in outside if edge[0] == target)
    return frozenset(dark)
