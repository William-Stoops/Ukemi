"""The squarified treemap of the report's map (Bruls, Huizing and van Wijk, 2000).

Rectangles are laid out in rows along the shorter side of the space left; an item joins the
current row while doing so does not make the row's worst aspect ratio worse. The result keeps
rectangles close to squares, which keeps small modules visible and their labels readable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, slots=True)
class Rect:
    """An axis-aligned rectangle, in the units of the map."""

    x: float
    y: float
    width: float
    height: float


def squarify(weights: Sequence[float], width: float, height: float) -> tuple[Rect, ...]:
    """Lay out one rectangle per positive weight, with areas proportional to the weights.

    Returns:
        The rectangles in the order of ``weights``, covering ``width`` x ``height``.

    Raises:
        ValueError: A weight is not positive, or the space is empty.
    """
    if any(weight <= 0 for weight in weights) or width <= 0 or height <= 0:
        raise ValueError("a treemap needs positive weights and a non-empty space")
    if not weights:
        return ()
    scale = width * height / sum(weights)
    order = sorted(range(len(weights)), key=lambda index: -weights[index])
    areas = [weights[index] * scale for index in order]
    placed: list[Rect] = []
    space = Rect(0.0, 0.0, width, height)
    start = 0
    while start < len(areas):
        side = min(space.width, space.height)
        end = start + 1
        while end < len(areas) and _worst(areas[start : end + 1], side) <= _worst(
            areas[start:end], side
        ):
            end += 1
        row, space = _lay_row(areas[start:end], space)
        placed.extend(row)
        start = end
    by_index = dict(zip(order, placed, strict=True))
    return tuple(by_index[index] for index in range(len(weights)))


def _worst(row: Sequence[float], side: float) -> float:
    """The worst aspect ratio of ``row`` laid along a side of length ``side``."""
    total = sum(row)
    return max(side * side * max(row) / (total * total), total * total / (side * side * min(row)))


def _lay_row(row: Sequence[float], space: Rect) -> tuple[list[Rect], Rect]:
    """Place ``row`` along the shorter side of ``space``; return it and the space left."""
    total = sum(row)
    rects = []
    if space.width >= space.height:  # a column on the left
        thickness = total / space.height
        offset = space.y
        for area in row:
            rects.append(Rect(space.x, offset, thickness, area / thickness))
            offset += area / thickness
        left = Rect(space.x + thickness, space.y, space.width - thickness, space.height)
    else:  # a row on top
        thickness = total / space.width
        offset = space.x
        for area in row:
            rects.append(Rect(offset, space.y, area / thickness, thickness))
            offset += area / thickness
        left = Rect(space.x, space.y + thickness, space.width, space.height - thickness)
    return rects, left
