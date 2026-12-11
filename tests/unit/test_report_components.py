"""The SVG components of the report (report-design.md, 6.2 and 8.3), as numbers."""

from __future__ import annotations

import locale
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.area_reports import NOW, area, layer
from ukemi.application.report_map_svg import fit, map_drawing
from ukemi.application.report_svg import (
    CURVE_NARROW,
    CURVE_WIDE,
    GAP,
    PALETTE,
    ai_bar,
    ball,
    balls,
    curve_view,
    figure,
    month_chart,
    state_bar,
    timeline_view,
)
from ukemi.application.report_text import long_date
from ukemi.application.report_view_file import Bar
from ukemi.domain.archmap import MapGraph
from ukemi.domain.knowledge import State
from ukemi.domain.priority import Source
from ukemi.domain.signals import EntryKind


def test_a_harvey_ball_changes_shape_with_the_state_and_greys_when_estimated():
    well = ball(State.WELL_KNOWN, measured=True, size=16)
    assert (well.centre, well.radius, well.disc, well.sector, well.slash) == (
        8,
        6.5,
        True,
        None,
        None,
    )
    fragile = ball(State.FRAGILE, measured=True, size=16)
    assert fragile.sector == "M8 1.5A6.5 6.5 0 0 1 8 14.5Z"  # noon to six o'clock
    assert fragile.stroke == PALETTE["AMBER_STROKE"]
    assert (
        ball(State.BARELY_KNOWN, measured=True, size=16).sector
        == "M8 8L8 1.5A6.5 6.5 0 0 1 14.5 8Z"
    )
    nobody = ball(State.NOBODY_KNOWS, measured=False, size=16)
    assert nobody.slash == (4.1, 11.9, 11.9, 4.1)
    assert (nobody.stroke, nobody.dashed) == (PALETTE["LINE"], True)
    assert len({b.id for b in balls()}) == 16


def test_a_figure_is_one_and_a_quarter_times_as_tall_as_wide():
    person = figure(24)
    assert (person.height, person.head) == (30, (12, 6, 4.56))
    assert person.body == "M4.32 29C4.32 15.6 19.68 15.6 19.68 29Z"


@given(st.lists(st.integers(min_value=1, max_value=10_000), min_size=1, max_size=4))
def test_the_segments_of_a_bar_fill_it_with_2_px_between_them(lines):
    parts = [(state, Source.ESTIMATED, n) for state, n in zip(State, lines, strict=False)]
    segments = state_bar(parts, 140)
    end = segments[-1].x + segments[-1].width
    assert end == pytest.approx(140, abs=0.05)
    for left, right in pairwise(segments):
        assert right.x - (left.x + left.width) == pytest.approx(GAP, abs=0.02)


def test_the_ai_bar_splits_people_and_agents():
    assert ai_bar(0.0, 96) == (96, 96, 0.0)
    assert ai_bar(1.0, 96) == (0.0, 0.0, 96)
    assert ai_bar(0.25, 96) == (70.5, 72.5, 23.5)


def test_the_monthly_chart_stacks_agents_over_people_on_the_busiest_scale():
    bars = (Bar("Jul", 0, 0, "0"), Bar("Aug", 70, 70, "140"), Bar("Sep", 35, 0, "35"))
    chart = month_chart(bars, (360, 190))
    empty, busy, half = chart.bars
    assert (empty.people_height, empty.agents_height) == (0, 0)
    assert busy.people_height + GAP + busy.agents_height == pytest.approx(chart.base - 24)
    assert busy.total_y < busy.agents_y
    assert busy.agents_y + busy.agents_height + GAP == pytest.approx(busy.people_y)
    assert half.people_height == pytest.approx((chart.base - 24 - GAP) / 4)


def test_the_timeline_ticks_each_month_and_lifts_a_dot_that_would_touch_the_last():
    days = [datetime(2026, 9, 22, tzinfo=UTC), datetime(2026, 9, 23, tzinfo=UTC)]
    days.append(datetime(2026, 11, 15, tzinfo=UTC))
    view = timeline_view(days, NOW, 6)
    assert [label for _, label in view.ticks] == ["Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    first, second, third = view.dots
    assert second.y < first.y
    assert third.y == first.y


def test_fit_cuts_long_names_with_an_ellipsis():
    assert fit("Order routing", 17) == "Order routing"
    assert fit("Market data normalisation", 17) == "Market data norm\N{HORIZONTAL ELLIPSIS}"


def test_the_map_has_an_entry_band_only_with_entry_areas_and_an_outside_band_with_services():
    api = replace(area("API"), entry_kinds=frozenset({EntryKind.HTTP}))
    ledger = replace(area("Ledger"), touched=(("Database", ("psycopg",)),))
    graph = MapGraph(
        ("api/", "ledger/"), ("Database",), (("api/", "ledger/"),),
        (("ledger/", "Database"),), frozenset({("api/", "ledger/")}), 0,
    )  # fmt: skip
    drawing = map_drawing(replace(layer(api, ledger), map=graph))
    assert drawing is not None
    assert [b.title for b in drawing.bands] == ["Entry points", "Inside your code", "Outside"]
    api_box, ledger_box = drawing.areas
    assert (api_box.box.key, ledger_box.box.key) == ("api/", "ledger/")
    assert api_box.x + drawing.box_width < ledger_box.x
    entry_band, inside, outside = drawing.bands
    assert entry_band.x + entry_band.width == inside.x  # the bands meet mid-gap
    assert outside.x + outside.width == drawing.width
    assert drawing.categories[0].libraries == "psycopg"
    assert [e.dark for e in drawing.edges] == [True, False]
    plain = replace(layer(area("Ledger")), map=MapGraph(("ledger/",), (), (), (), frozenset(), 0))
    assert [b.title for b in map_drawing(plain).bands] == ["Inside your code"]
    assert map_drawing(layer(area("Ledger"))) is None


def _months(last_share=1.0):
    earlier = tuple((NOW - timedelta(days=30 * k), None) for k in range(11, 0, -1))
    return (*earlier, (NOW, last_share))


def test_dates_and_months_are_english_whatever_the_locale():
    for name in ("fr_FR.UTF-8", "de_DE.UTF-8"):
        try:
            locale.setlocale(locale.LC_TIME, name)
            break
        except locale.Error:
            continue
    try:
        assert long_date(NOW) == "11 December 2026"
        months = [p.month for p in curve_view(_months(), CURVE_WIDE).points]
        assert months == ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
                          "Nov", "Dec"]  # fmt: skip
    finally:
        locale.setlocale(locale.LC_TIME, "C")


def test_the_narrow_curve_names_every_third_month_ending_with_the_last():
    points = curve_view(_months(), CURVE_NARROW).points
    assert [p.month for p in points if p.named] == ["Mar", "Jun", "Sep", "Dec"]
    assert points[0].value == "\N{EN DASH}"  # before the first commit
    assert points[-1].value == "100%"
