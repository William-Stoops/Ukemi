"""The exact texts of the report page (report-design.md, section 2)."""

from __future__ import annotations

import dataclasses
import locale
from datetime import UTC, datetime, timedelta

import pytest

from ukemi.application import report_view as view
from ukemi.application.report import Report
from ukemi.application.report_svg import CURVE_NARROW, CURVE_WIDE, TALL, WIDE, curve_view, map_view
from ukemi.domain.knowledge import Estimate, State
from ukemi.domain.measurement import Measurement
from ukemi.domain.priority import assess, look_first

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)


def report(estimates, *, lines=None, critical=(), measured=None, fan_in=None, team=(4, False)):
    lines = lines or dict.fromkeys(estimates, 100)
    assessed = assess(lines, estimates, measured or {}, set(critical), fan_in or {}, {})
    known = sum(a.lines for a in assessed if a.state is State.WELL_KNOWN)
    total = sum(a.lines for a in assessed)
    drilled = sum(1 for a in assessed if a.measurement)
    measured_count = sum(1 for a in assessed if a.measurement and a.measurement.state)
    months = tuple((NOW - timedelta(days=30 * k), None) for k in range(11, 0, -1))
    return Report(
        "shop", NOW, assessed, look_first(assessed), known / total, (*months, (NOW, known / total)),
        team[0], team[1], drilled, measured_count,
    )  # fmt: skip


def estimate(state, knowers=0, remembering=None, last_days=None):
    last = None if last_days is None else NOW - timedelta(days=last_days)
    return Estimate(state, knowers, knowers if remembering is None else remembering, last, knowers)


WELL, FRAGILE = estimate(State.WELL_KNOWN, 2), estimate(State.FRAGILE, 1)
BARELY, NOBODY = estimate(State.BARELY_KNOWN), estimate(State.NOBODY_KNOWS)
FORGOTTEN = estimate(State.FRAGILE, 2, 0, 400)  # both authors forget it
FADING = estimate(State.FRAGILE, 3, 1, 30)  # one of three authors still remembers it


@pytest.mark.parametrize(
    ("estimates", "critical", "expected"),
    [
        ({"a.py": NOBODY, "b.py": WELL}, ("a.py",), "Nobody on the current team knows the critical module."),
        ({"a.py": NOBODY, "b.py": NOBODY, "c.py": WELL}, ("a.py", "b.py", "c.py"),
         "Nobody on the current team knows 2 of the 3 critical modules."),
        ({"a.py": FRAGILE, "b.py": NOBODY}, (), "None of the code is well known by the current team."),
        ({"a.py": WELL, "b.py": FRAGILE, "c.py": NOBODY}, (), "Only 33% of the code is well known by the current team."),
        ({"a.py": WELL, "b.py": WELL, "c.py": FRAGILE}, (),
         "67% of the code is well known, but 1 module is fragile."),
        ({"a.py": WELL, "b.py": WELL, "c.py": FRAGILE, "d.py": FRAGILE, "e.py": WELL, "f.py": WELL},
         (), "67% of the code is well known, but 2 modules are fragile."),
        ({"a.py": WELL}, (), "100% of the code is well known by the current team."),
    ],
)  # fmt: skip
def test_the_title_gives_the_conclusion_by_the_first_rule_that_applies(
    estimates, critical, expected
):
    assert view.title(report(estimates, critical=critical)) == expected


def test_the_context_and_source_lines():
    shown = report({"a.py": WELL, "b.py": FRAGILE}, lines={"a.py": 12000, "b.py": 480})
    assert (
        view.context_line(shown)
        == "shop · 2 modules · 12\N{THIN SPACE}480 lines of code · 11 December 2026"
    )
    assert view.source_line(shown) == (
        "Estimated from git history only: no drill has been run on this code yet. "
        "Team: the 4 people who changed this code in the last 12 months."
    )
    some = Measurement(1, 2, 1, None, None, None)
    drilled = report({"a.py": WELL}, measured={"a.py": some}, team=(1, True))
    assert view.source_line(drilled) == (
        "Estimated from git history: drills ran on 1 module, none yet with 3 participants. "
        "Team: 1 person, from the team file."
    )
    enough = Measurement(2, 3, 3, 0.9, State.WELL_KNOWN, 25)
    measured = report({"a.py": NOBODY, "b.py": WELL}, measured={"a.py": enough})
    assert view.source_line(measured).startswith(
        "Measured by drills on 1 module, estimated from git history on the other 1."
    )
    assert view.drill_rows(measured) == (view.DrillRow("a.py", 2, "3 of 3", "25 min"),)
    assert view.drill_rows(drilled) == (
        view.DrillRow("a.py", 1, "fewer than 3 people", "\N{EN DASH}"),
    )


def test_each_module_to_look_at_first_has_its_reason():
    low = Measurement(1, 4, 1, 0.25, State.BARELY_KNOWN, 40)
    shown = report(
        {"crit.py": NOBODY, "low.py": WELL, "used.py": NOBODY, "lone.py": NOBODY, "old.py": BARELY},
        critical=("crit.py",), measured={"low.py": low}, fan_in={"used.py": 1},
    )  # fmt: skip
    reasons = {r.path: r.text for r in view.reasons(shown)}
    assert reasons == {
        "crit.py": "Critical, and nobody on the team knows it.",
        "low.py": "Only 1 of 4 drill participants pass it.",
        "used.py": "Nobody on the team knows it; 1 module imports it.",
        "lone.py": "Nobody on the team knows it.",
        "old.py": "People on the team changed it but none of them wrote enough of it.",
    }
    fragile = report(
        {"a.py": FRAGILE, "b.py": FRAGILE, "c.py": FORGOTTEN, "d.py": FADING}, critical=("a.py",)
    )
    assert [r.text for r in view.reasons(fragile)] == [
        "Critical, and only one person on the team knows it.",
        "Only one person on the team knows it.",
        "None of its 2 authors on the team has changed it in 400 days.",
        "Only one of its 3 authors on the team still remembers it.",
    ]
    nobody_passes = Measurement(1, 3, 0, 0.0, State.NOBODY_KNOWS, None)
    (reason,) = view.reasons(report({"z.py": WELL}, measured={"z.py": nobody_passes}))
    assert reason.text == "None of the 3 drill participants passes it."
    assert view.reasons(report({"a.py": WELL})) == ()


def test_the_barely_known_reason_says_what_the_legend_says():
    # A reader checks a module's reason against the legend: one state, one wording.
    (reason,) = view.reasons(report({"a.py": BARELY}))
    clause = reason.text.removesuffix(".")
    (legend,) = [line for line in view.LEGEND if line.startswith("Barely known: ")]
    assert legend.startswith(f"Barely known: {clause[0].lower()}{clause[1:]}, or ")


def test_a_tooltip_says_state_source_people_drills_and_importance():
    enough = Measurement(2, 3, 2, 0.6, State.FRAGILE, 25)
    shown = report({"pkg/a.py": WELL}, measured={"pkg/a.py": enough}, critical=("pkg/a.py",))
    (cell,) = map_view(shown.assessments, WIDE).cells
    assert cell.tip == (
        "pkg/a.py",
        "Fragile, measured by drills",
        "100 lines · 2 authors on the team",
        "2 of 3 participants passed · 2 exercises",
        "Critical path",
        "0 modules import it · 0 changes in the last 90 days",
    )
    assert cell.aria_label.startswith("pkg/a.py. Fragile, measured by drills. 100 lines")
    (estimated,) = map_view(report({"a.py": FRAGILE}).assessments, TALL).cells
    assert estimated.tip[1:4] == (
        "Fragile, estimated from git",
        "100 lines · 1 author on the team",
        "No drill yet",
    )
    assert estimated.hatch == "hatch-on-ink"


@pytest.mark.parametrize(
    ("estimated", "authors"),
    [
        (FORGOTTEN, "2 authors on the team, forgetting it"),
        (FADING, "3 authors on the team, 1 remembering it"),
        (BARELY, "no author on the team"),
    ],
)
def test_a_tooltip_counts_the_team_s_authors_and_those_who_remember(estimated, authors):
    (cell,) = map_view(report({"a.py": estimated}).assessments, WIDE).cells
    assert cell.tip[2] == f"100 lines · {authors}"


def test_dates_and_months_are_english_whatever_the_locale(monkeypatch):
    for name in ("fr_FR.UTF-8", "de_DE.UTF-8"):
        try:
            locale.setlocale(locale.LC_TIME, name)
            break
        except locale.Error:
            continue
    try:
        assert view.long_date(NOW) == "11 December 2026"
        months = [p.month for p in curve_view(report({"a.py": WELL}).months, CURVE_WIDE).points]
        assert months == [
            "Jan",
            "Feb",
            "Mar",
            "Apr",
            "May",
            "Jun",
            "Jul",
            "Aug",
            "Sep",
            "Oct",
            "Nov",
            "Dec",
        ]
    finally:
        locale.setlocale(locale.LC_TIME, "C")


def test_the_narrow_curve_names_every_third_month_ending_with_the_last():
    points = curve_view(report({"a.py": WELL}).months, CURVE_NARROW).points
    assert [p.month for p in points if p.named] == ["Mar", "Jun", "Sep", "Dec"]
    assert points[0].value == "\N{EN DASH}"  # before the first commit
    assert points[-1].value == "100%"


def test_the_explanation_counts_the_trailers_that_name_no_known_agent():
    plain = report({"a.py": WELL})
    assert len(view.explanation(plain, "1.0")) == 2
    paired = dataclasses.replace(plain, unknown_co_authors=("A <a@x.io>", "B <b@x.io>"))
    assert view.explanation(paired, "1.0")[1] == (
        "Commit trailers name 2 co-authors not on the list of known AI agents; those commits "
        "count as their authors' own."
    )
