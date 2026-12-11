"""The squarified treemap: inside its bounds, without overlap, areas as the weights."""

from __future__ import annotations

import itertools

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ukemi.domain.treemap import Rect, squarify

EPSILON = 1e-6
weights_strategy = st.lists(st.integers(1, 5000), min_size=1, max_size=60)
spaces = st.sampled_from([(1000.0, 625.0), (600.0, 800.0), (100.0, 100.0)])


@given(weights_strategy, spaces)
def test_rectangles_fill_the_space_without_overlap(weights, space):
    width, height = space
    rects = squarify(weights, width, height)
    assert len(rects) == len(weights)
    for rect in rects:
        assert rect.x >= -EPSILON
        assert rect.y >= -EPSILON
        assert rect.x + rect.width <= width + 1e-6 * width
        assert rect.y + rect.height <= height + 1e-6 * height
    for first, second in itertools.combinations(rects, 2):
        assert _overlap(first, second) <= EPSILON * width * height


@given(weights_strategy, spaces)
def test_areas_follow_the_weights(weights, space):
    width, height = space
    total = sum(weights)
    for weight, rect in zip(weights, squarify(weights, width, height), strict=True):
        assert rect.width * rect.height == pytest.approx(weight / total * width * height, rel=0.01)


def test_the_paper_s_example_lays_out_as_published():
    # Bruls et al., figure 3: weights 6, 6, 4, 3, 2, 2, 1 in a 6 x 4 rectangle.
    rects = squarify([6, 6, 4, 3, 2, 2, 1], 6, 4)
    assert rects[:2] == (Rect(0, 0, 3, 2), Rect(0, 2, 3, 2))
    assert sum(r.width * r.height for r in rects) == pytest.approx(24)


def test_a_weight_that_is_not_positive_is_refused():
    with pytest.raises(ValueError, match="positive"):
        squarify([3, 0], 10, 10)
    assert squarify([], 10, 10) == ()


def _overlap(a: Rect, b: Rect) -> float:
    width = min(a.x + a.width, b.x + b.width) - max(a.x, b.x)
    height = min(a.y + a.height, b.y + b.height) - max(a.y, b.y)
    return max(0.0, width) * max(0.0, height)
