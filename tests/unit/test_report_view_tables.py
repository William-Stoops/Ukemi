"""The overview's tables, folds, header and footer (report-design.md, 3, 4.4 and 4.5)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from tests.unit.area_reports import NOW, area, layer
from ukemi.application import report_view_tables as tables
from ukemi.domain.knowledge import State
from ukemi.domain.priority import Source
from ukemi.domain.suggestion import Status


def with_figures(report, **changes):
    return replace(report, figures=replace(report.figures, **changes))


def test_the_header_names_the_repository_the_team_and_the_date():
    assert tables.header("desk", 14, NOW) == "desk, team of 14, 11 December 2026."


def test_a_row_shows_passes_only_for_a_measured_area():
    measured = with_figures(
        area("Ledger", tried=3, proven=1),
        state=State.FRAGILE,
        state_measured=True,
        ai_share=0.224,
        last_drill=NOW - timedelta(days=15),
        lines=6100,
        code_by_state=(
            (State.FRAGILE, Source.MEASURED, 4000),
            (State.BARELY_KNOWN, Source.ESTIMATED, 2100),
        ),
    )
    few = area("Market data", tried=2)
    none = area("Payments")
    ledger, market, payments = tables.rows((measured, few, none), NOW)
    assert (ledger.proven, ledger.tried, ledger.people) == (1, 3, None)
    assert (ledger.ai, ledger.last_drill, ledger.lines) == ("22%", "26 Nov", "6\N{THIN SPACE}100")
    assert (market.proven, market.people) == (None, "Fewer than 3 drilled")
    assert (payments.people, payments.ai, payments.last_drill) == (
        "No drill yet",
        "\N{EN DASH}",
        "No drill yet",
    )


def test_the_title_follows_the_dashboard_and_other_areas_go_worst_first():
    built = layer(
        area("Ledger"),
        with_figures(area("Reporting", status=Status.NONE), state=State.WELL_KNOWN, lines=900),
        with_figures(area("Back office", status=Status.NONE), state=State.BARELY_KNOWN, lines=50),
        with_figures(area("Shared", status=Status.NONE), state=State.BARELY_KNOWN, lines=500),
    )
    assert tables.table_title(built) == "Critical areas"
    assert [r.area.name for r in tables.other_areas(built)] == [
        "Shared",
        "Back office",
        "Reporting",
    ]
    assert tables.table_title(layer(area("Risk", status=Status.SUGGESTED))) == "Suggested areas"


def test_a_file_slug_comes_from_its_path():
    assert tables.module_slug("src/desk/routing/matcher.py") == "src-desk-routing-matcher-py"
