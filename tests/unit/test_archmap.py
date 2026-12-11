"""What the architecture map draws (knowledge-model.md, 12.10)."""

from __future__ import annotations

from ukemi.domain.archmap import OTHER_SERVICES, MapInput, map_graph

CATALOGUE = (
    "Payment services", "Database", "Message queue", "HTTP services", "Cloud services",
)  # fmt: skip
KEYS = (
    "api", "auth", "routing", "risk", "marketdata", "payments", "ledger",
    "shared", "backoffice", "reporting", "notifications",
)  # fmt: skip
EDGES = frozenset(
    {
        ("api", "auth"), ("auth", "routing"), ("routing", "risk"), ("marketdata", "routing"),
        ("api", "payments"), ("payments", "ledger"), ("backoffice", "ledger"),
        ("reporting", "backoffice"),
        *((key, "shared") for key in KEYS if key != "shared"),
    }
)  # fmt: skip


def given(**changes):
    values = {
        "keys": KEYS,
        "confirmed": frozenset({"routing", "payments"}),
        "suggested": frozenset({"risk"}),
        "entry": frozenset({"api"}),
        "shared": frozenset({"shared"}),
        "dependents": {"ledger": 9, "auth": 7},
        "edges": EDGES,
        "touched": {
            "payments": ("Payment services", "Database"),
            "ledger": ("Database",),
            "marketdata": ("HTTP services",),
            "risk": ("Message queue", "Cloud services"),
        },
        "catalogue": CATALOGUE,
    }
    return MapInput(**(values | changes))


def test_the_map_keeps_what_must_not_fail_and_its_neighbours_without_shared_libraries():
    graph = map_graph(given())
    assert graph.areas == ("api", "auth", "ledger", "marketdata", "payments", "risk", "routing")
    assert ("routing", "risk") in graph.edges
    assert all("shared" not in edge for edge in graph.edges)
    assert graph.left_out == 3  # backoffice, reporting, notifications; shared is named apart


def test_beyond_4_categories_the_last_in_the_catalogue_are_other_services():
    graph = map_graph(given())
    assert graph.categories == ("Payment services", "Database", "Message queue", OTHER_SERVICES)
    assert ("marketdata", OTHER_SERVICES) in graph.outside
    assert ("risk", OTHER_SERVICES) in graph.outside


def test_the_path_from_an_entry_point_reaches_each_confirmed_area_and_its_outside():
    dark = map_graph(given()).dark
    assert dark == {
        ("api", "auth"), ("auth", "routing"),  # to routing
        ("api", "payments"), ("payments", "Payment services"), ("payments", "Database"),
    }  # fmt: skip
    assert map_graph(given(entry=frozenset())).dark == frozenset()


def test_at_most_14_areas_are_drawn_what_must_not_fail_first():
    keys = tuple(f"a{i:02}" for i in range(20))
    edges = frozenset((key, "a00") for key in keys[1:])  # all linked to a confirmed area
    graph = map_graph(
        given(
            keys=keys,
            confirmed=frozenset({"a00"}),
            suggested=frozenset({"a19"}),
            entry=frozenset(),
            shared=frozenset(),
            dependents={f"a{i:02}": i for i in range(20)},
            edges=edges,
            touched={},
        )
    )
    assert len(graph.areas) == 14
    assert {"a00", "a19"} <= set(graph.areas)  # confirmed and suggested first
    assert "a01" not in graph.areas  # then by dependents, the fewest left out
    assert graph.left_out == 6


def test_the_same_input_gives_the_same_map():
    assert map_graph(given()) == map_graph(given())
