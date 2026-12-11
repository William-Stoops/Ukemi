"""The architecture view (report-design.md, section 6)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from tests.unit.area_reports import NOW, area, layer
from ukemi.application import report_view_map as view
from ukemi.domain.archmap import MapGraph
from ukemi.domain.signals import EntryKind
from ukemi.domain.suggestion import Signal, Status

SUGGESTED, NONE = Status.SUGGESTED, Status.NONE


@pytest.mark.parametrize(
    ("areas", "expected"),
    [
        ((area("Risk", tried=4), area("Ledger", tried=4, lines=500), area("Payments", tried=4, proven=3)),
         "3 areas must not fail. Ledger is one of them, and nobody has proven they can work on it."),
        ((area("Risk", tried=4),), "Risk must not fail, and nobody has proven they can work on it."),
        ((area("Risk"), area("Ledger"), area("Search", status=SUGGESTED)),
         "2 areas must not fail. Ukemi suggests 1 more."),
        ((area("Risk"), area("Search", status=NONE)), "1 area must not fail."),
        ((area("Risk", status=SUGGESTED), area("Ledger", status=SUGGESTED)),
         "Ukemi suggests that 2 areas must not fail. Confirm them below."),
        ((area("Risk", status=SUGGESTED),), "Ukemi suggests that 1 area must not fail. Confirm it below."),
        ((area("Risk", status=NONE),), "Ukemi found no area that must not fail."),
    ],
)  # fmt: skip
def test_the_title_counts_what_must_not_fail(areas, expected):
    assert view.title(layer(*areas)) == expected


def drawn(*areas, edges=(), outside=(), categories=(), left_out=0):
    keys = tuple(r.area.key for r in areas)
    graph = MapGraph(keys, categories, edges, outside, frozenset(), left_out)
    return replace(layer(*areas), map=graph)


def test_the_note_names_the_shared_libraries_and_counts_the_areas_left_out():
    built = replace(drawn(area("Utils"), left_out=4), shared=("Utils",))
    assert view.note(built) == (
        "Left out: utils, used by most areas. 4 areas that no must-not-fail area touches are left "
        "out."
    )
    assert view.note(drawn(area("Risk"), left_out=1)) == (
        "1 area that no must-not-fail area touches is left out."
    )
    assert view.note(drawn(area("Risk"))) is None


def test_each_box_says_its_state_and_how_it_is_known():
    measured = area("Risk", tried=4, proven=2)
    entry = replace(
        area("API", status=NONE), entry_kinds=frozenset({EntryKind.HTTP, EntryKind.CLI})
    )
    risk, api = view.area_boxes(drawn(measured, entry))
    assert (risk.line, risk.kinds, risk.label) == (
        "Fragile, 2 proven",
        None,
        "Risk: fragile, holds, must not fail",
    )
    assert (api.line, api.kinds, api.label) == (
        "Fragile, estimated",
        "HTTP routes and command line",
        "API: fragile, holds, probably",
    )


def test_categories_gather_the_libraries_of_the_drawn_areas():
    risk = replace(area("Risk"), touched=(("Database", ("psycopg",)), ("Queues", ("kombu",))))
    ledger = replace(area("Ledger"), touched=(("Database", ("sqlalchemy",)),))
    built = drawn(
        risk, ledger, categories=("Database", "Other services"),
        outside=(("ledger/", "Database"), ("risk/", "Database"), ("risk/", "Other services")),
        edges=(("risk/", "ledger/"),),
    )  # fmt: skip
    assert view.category_boxes(built) == (
        view.CategoryBox("Database", "psycopg, sqlalchemy"),
        view.CategoryBox("Other services", "kombu"),
    )
    assert view.links(built) == (
        "Risk imports Ledger.",
        "Ledger calls Database.",
        "Risk calls Database.",
        "Risk calls Other services.",
    )


def test_what_ukemi_found_lists_the_confirmed_areas_then_the_suggested_with_their_lines():
    listed = area("Ledger")
    search = replace(
        area("Search", status=SUGGESTED),
        signals=frozenset({Signal.MANY_DEPENDENTS, Signal.BREAKS_OFTEN}), fixes_90=4,
    )  # fmt: skip
    search = replace(search, figures=replace(search.figures, dependents=31, churn_90=9))
    declared = replace(search.area, globs=("src/search/**", "src/index.py"))
    rows = view.found(layer(search, area("Docs", status=NONE), listed), NOW)
    assert [(r.area.name, r.why, r.dependents, r.fixes) for r in rows] == [
        ("Ledger", "You listed it in critical_paths.", "0", "0"),
        ("Search", "31 files outside search import it. 4 fixes or reverts and 9 changes in the "
                   "last 90 days.", "31", "4"),
    ]  # fmt: skip
    assert rows[0].fold is None
    assert rows[1].fold == view.Fold(
        "To confirm, add this line under critical_paths in .ukemi.yml:",
        ('  - "search/**"',),
        "To dismiss, add it under not_critical instead.",
    )
    several = view.fold(replace(search, area=declared))
    assert (several.confirm, several.lines, several.dismiss) == (
        "To confirm, add these lines under critical_paths in .ukemi.yml:",
        ('  - "src/search/**"', '  - "src/index.py"'),
        "To dismiss, add them under not_critical instead.",
    )
