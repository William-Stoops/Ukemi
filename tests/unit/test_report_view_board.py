"""The dashboard, its figures, "Needs you" and "Last 30 days" (report-design.md, 4.2, 4.3)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from tests.unit.area_reports import NOW, area, layer
from ukemi.application import report_view_board as board
from ukemi.application.report_areas import DrillStats, DrillTaken
from ukemi.domain.suggestion import Status

ROUTING = area("Order routing", tried=4, proven=0, tf=0, former=2)
LEDGER = area("Ledger", tried=3, proven=1)
AUTH = area("Authentication", tried=6, proven=2)
MARKET = area("Market data", tf=1)


def test_the_heading_counts_the_measured_areas_that_hold():
    assert board.heading(layer(ROUTING, LEDGER, AUTH, MARKET)) == (
        "1 of 4 critical areas would hold if one person were missing"
    )
    assert board.heading(layer(MARKET)) == "Nothing measured yet"
    assert board.heading(layer(AUTH)) == "Your critical area would hold if one person were missing"
    assert board.note(layer(ROUTING, MARKET)) == "1 not measured yet"
    assert board.note(layer(MARKET)) == "Estimated from git history"
    assert board.note(layer(AUTH)) is None


def test_each_column_has_its_figures_label_and_note():
    shown, more = board.columns(layer(ROUTING, LEDGER, MARKET, area("Big", tf=7)))
    routing, ledger, market, big = shown
    assert (routing.label, routing.note, routing.filled, routing.empty) == (
        "Nobody", "0 of 4 passed", 0, 2,
    )  # fmt: skip
    assert (ledger.label, ledger.filled, ledger.empty) == ("One person", 1, 1)
    assert (market.label, market.note) == ("One person, probably", "1 key author on the team")
    assert (big.note, big.filled, big.more) == ("More than 3 key authors on the team", 3, 1)
    assert routing.spoken == "Order routing: Nobody. 0 of 4 passed."
    assert more is None


def test_beyond_8_columns_a_line_says_how_many_more():
    shown, more = board.columns(layer(*(area(f"Area {i}") for i in range(11))))
    assert (len(shown), more) == (8, "And 3 more in the table below.")


@pytest.mark.parametrize(
    ("drills", "share", "share_t3", "expected"),
    [
        (DrillStats(12, 1080, ()), 0.26, 0.09,
         "26% of the critical code is measured as well known, up 17 points in 3 months. "
         "12 people took a drill in the last 90 days, 18 hours in all."),
        (DrillStats(1, 45, ()), 0.5, 0.5,
         "50% of the critical code is measured as well known. "
         "1 person took a drill in the last 90 days, 45 minutes in all."),
        (DrillStats(3, None, ()), 0.2, 0.3,
         "20% of the critical code is measured as well known, down 10 points in 3 months. "
         "3 people took a drill in the last 90 days."),
        (DrillStats(0, None, ()), None, None, "No drill in the last 90 days."),
    ],
)  # fmt: skip
def test_the_sentence_of_figures_shows_each_part_that_has_data(drills, share, share_t3, expected):
    parts = board.figures(layer(AUTH, drills=drills, share=share, share_t3=share_t3))
    assert "".join(text for text, _ in parts) == expected


def test_needs_you_lists_what_only_the_cto_can_decide_three_at_most():
    needs = board.needs(layer(ROUTING, LEDGER, area("Risk checks", status=Status.SUGGESTED)))
    assert [n.title for n in needs] == ["Order routing", "Ledger", "Confirm what must not fail"]
    assert needs[0].why == (
        "4 people took a drill here in the last 90 days and none passed. "
        "None of its main authors is on the team any more."
    )
    assert needs[0].todo == (
        "Plan a walkthrough of order_routing/ with the team, then run a drill to check it worked."
    )
    assert needs[1].todo == "Give the next change in ledger to someone else, then run a drill."
    assert needs[2].why == "Ukemi suggests risk checks, from your imports and history."
    assert needs[2].link == "map"


def test_before_any_drill_the_cto_is_asked_to_run_one():
    (first,) = board.needs(layer(MARKET))
    assert (first.title, first.code) == ("Run a first drill", "ukemi drill new --for <logins>")
    assert board.needs(layer(AUTH)) == ()


def test_the_last_30_days_list_drills_with_their_people_only():
    drills = DrillStats(4, None, (DrillTaken(NOW - timedelta(days=2), ROUTING.area, 3),
                                  DrillTaken(NOW - timedelta(days=9), LEDGER.area, 1)))  # fmt: skip
    assert board.last_30_days(layer(AUTH, drills=drills), NOW) == (
        ("9 Dec", "Drill on order routing: 3 people took it."),
        ("2 Dec", "Drill on ledger: 1 person took it."),
    )
