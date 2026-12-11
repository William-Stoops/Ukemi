"""The layout of the architecture map (knowledge-model.md, 12.10)."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from ukemi.domain.archmap import MapGraph
from ukemi.domain.archmap_layout import layout


def graph(areas, edges, outside=(), dark=frozenset()):
    categories = tuple(dict.fromkeys(label for _, label in outside))
    return MapGraph(tuple(areas), categories, tuple(edges), tuple(outside), dark, 0)


def test_entry_areas_come_first_and_each_area_as_far_as_its_longest_chain():
    drawn = graph(
        ["api", "auth", "routing", "risk", "payments", "ledger"],
        [("api", "auth"), ("auth", "routing"), ("routing", "risk"), ("api", "payments"),
         ("payments", "ledger"), ("api", "routing")],
        outside=[("payments", "Payment services")],
        dark=frozenset({("api", "payments")}),
    )  # fmt: skip
    placed = layout(drawn, frozenset({"api"}))
    columns = {node: box.column for node, box in placed.boxes.items()}
    assert columns == {
        "api": 0, "auth": 1, "payments": 1, "routing": 2, "ledger": 2, "risk": 3,
        "Payment services": 4,
    }  # fmt: skip
    dark = [edge for edge in placed.edges if edge.dark]
    assert [(e.source, e.target) for e in dark] == [("api", "payments")]


def test_a_cycle_shares_a_column():
    placed = layout(graph(["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "b")]), frozenset({"a"}))
    assert placed.boxes["b"].column == placed.boxes["c"].column == 1


def on_side(point, box):
    x, y = point
    on_x = box.x - 0.01 <= x <= box.right + 0.01
    on_y = box.y - 0.01 <= y <= box.bottom + 0.01
    vertical_side = abs(x - box.x) < 0.01 or abs(x - box.right) < 0.01
    horizontal_side = abs(y - box.y) < 0.01 or abs(y - box.bottom) < 0.01
    return (vertical_side and on_y) or (horizontal_side and on_x)


names = st.sampled_from([f"area{i}" for i in range(9)])
graphs = st.builds(
    lambda areas, pairs, labels: graph(
        sorted(areas),
        sorted({(a, b) for a, b in pairs if a in areas and b in areas and a != b}),
        sorted({(a, label) for a, label in labels if a in areas}),
    ),
    st.sets(names, min_size=1, max_size=9),
    st.lists(st.tuples(names, names), max_size=20),
    st.lists(st.tuples(names, st.sampled_from(["Database", "Queue"])), max_size=4),
)


@settings(max_examples=200)
@given(graphs, st.sets(names, max_size=2))
def test_boxes_never_overlap_fit_the_map_and_edges_join_sides(drawn, entry):
    placed = layout(drawn, frozenset(entry))
    boxes = list(placed.boxes.values())
    for i, a in enumerate(boxes):
        assert a.x >= 0
        assert a.right <= placed.width + 0.01
        assert a.y >= 0
        assert a.bottom <= placed.height + 0.01
        for b in boxes[i + 1 :]:
            assert a.right <= b.x or b.right <= a.x or a.bottom <= b.y or b.bottom <= a.y
    for edge in placed.edges:
        assert (edge.source, edge.target) in set(drawn.edges) | set(drawn.outside)
        assert on_side(edge.points[0], placed.boxes[edge.source])
        assert on_side(edge.points[-1], placed.boxes[edge.target])
        assert all(0 <= x <= placed.width and 0 <= y <= placed.height for x, y in edge.points)
    assert layout(drawn, frozenset(entry)) == placed
