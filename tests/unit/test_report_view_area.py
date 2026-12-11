"""An area's view (report-design.md, section 5)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from tests.unit.area_reports import NOW, area, layer
from ukemi.application import report_view_area as view
from ukemi.application.report_modules import ModuleFacts
from ukemi.domain.areas import Area
from ukemi.domain.knowledge import Estimate, State
from ukemi.domain.measurement import Attempt
from ukemi.domain.priority import Assessment, Source
from ukemi.domain.signals import EntryKind
from ukemi.domain.suggestion import Signal, Status


@pytest.mark.parametrize(
    ("report", "expected"),
    [
        (area("Order routing", tried=4, proven=0), "Nobody has proven they can work on order routing."),
        (area("Ledger", tried=3, proven=1), "One person has proven they can work on ledger."),
        (area("Payments", tried=6, proven=5), "5 people have proven they can work on payments."),
        (area("Risk", tf=0), "No drill result on risk yet, and no key author of it is on the team."),
        (area("Risk", tf=1), "No drill result on risk yet. Git counts one key author on the team."),
        (area("Risk", tf=3), "No drill result on risk yet. Git counts 3 key authors on the team."),
        (area("API gateway", tf=5),
         "No drill result on API gateway yet. Git counts more than 3 key authors on the team."),
    ],
)  # fmt: skip
def test_the_title_is_the_first_rule_that_applies(report, expected):
    assert view.title(report) == expected


def routing(**changes):
    report = area("Order routing", tried=4, proven=0, tf=0, former=2)
    figures = replace(
        report.figures, main_authors=2, ai_share=0.64, churn_90=12, dependents=23,
        former_last_change=datetime(2026, 7, 14, tzinfo=UTC),
    )  # fmt: skip
    return replace(
        report, figures=figures, fixes_90=3, entry_kinds=frozenset({EntryKind.HTTP}),
        touched=(("Trading venues (FIX)", ("quickfix",)), ("Database", ("psycopg",))),
        signals=frozenset(Signal), **changes,
    )  # fmt: skip


def test_the_subtitle_says_who_left_what_agents_wrote_and_how_often_it_broke():
    assert view.subtitle(routing()) == (
        "None of its main authors is on the team any more; the last one changed it on "
        "14 July 2026. AI agents wrote 64% of the lines added in the last 12 months. 3 fixes or "
        "reverts landed in the last 90 days. It is marked as must-not-fail in .ukemi.yml."
    )


def test_the_band_counts_passes_only_from_3_people():
    assert view.band(routing()) == view.Band(
        "0 of 4 passed",
        0,
        4,
        0,
        "The people who took a drill on order routing in the last 90 days.",
    )
    few = view.band(area("Ledger", tried=2))
    assert (few.heading, few.caption) == (
        "Fewer than 3 drilled",
        "Results stay hidden until 3 people have taken a drill here.",
    )
    assert view.band(area("Ledger")).heading == "No drill yet"


def test_the_timeline_shows_each_drill_with_its_people_only():
    report = routing()
    module = report.area.modules[0]
    attempts = (
        Attempt(module, "ann", "e1", False, _ago(80), 30, "Stale prices after a reconnect"),
        Attempt(module, "bo", "e1", False, _ago(79), 30, "Stale prices after a reconnect"),
        Attempt(module, "cy", "e2", True, _ago(26), 25, "Partial fills rounded twice"),
        Attempt(module, "ann", "e0", True, _ago(400), 20, "Too old"),
    )
    built = replace(layer(report), attempts=attempts)
    drills = view.timeline(report, built, NOW)
    assert [d.label for d in drills] == [
        "22 Sep, Stale prices after a reconnect, 2 people",
        "15 Nov, Partial fills rounded twice, 1 person",
    ]
    assert all("ann" not in d.label and "passed" not in d.label for d in drills)


def test_next_steps_and_why_it_must_not_fail():
    assert view.next_steps(routing()) == (
        ("You", "Plan a walkthrough of order_routing/ with the team. Drills measure what people "
                "know; they cannot replace authors who left."),
        ("Drill", "Its files weigh three times more when ukemi drill new picks the code."),
    )  # fmt: skip
    heading, blocks = view.why(routing())
    assert heading == "Why it must not fail"
    assert dict(blocks) == {
        "Many files depend on it": "23 files outside order routing import it.",
        "It changes and breaks often": "3 fixes or reverts and 12 changes in the last 90 days.",
        "It touches the outside": "It calls Trading venues (FIX) and Database (quickfix, psycopg).",
        "It handles requests": "An entry point is in it (HTTP routes).",
    }
    sixth = replace(routing(), status=Status.NONE)  # two signals, past the 5 suggestions
    assert view.why(sixth) == (
        "Where it sits",
        (("Where it sits", "23 files outside order routing import it."),),
    )
    loose = replace(area("Reporting", status=Status.NONE), signals=frozenset())
    assert view.next_steps(loose)[-1] == (
        "Drill",
        'Add "reporting/**" to critical_paths if it must not fail: drills will pick it more often.',
    )
    assert view.why(loose) == (
        "Where it sits",
        (("Where it sits", "0 files outside reporting import it."),),
    )


def test_the_files_come_least_known_first_with_their_last_human_change():
    paths = [f"ledger/m{i:02}.py" for i in range(14)]
    states = [State.WELL_KNOWN, State.NOBODY_KNOWS, State.FRAGILE] + [State.WELL_KNOWN] * 11
    assessments = {
        path: Assessment(
            path, 100 + i, state, Source.ESTIMATED, Estimate(state, 1, 1, None, 2), None,
            False, i, 0, 0.0, 0.0,
        )
        for i, (path, state) in enumerate(zip(paths, states, strict=True))
    }  # fmt: skip
    report = replace(area("Ledger"), area=Area("ledger/", "Ledger", "ledger/", "ledger",
                                                tuple(paths), ("ledger/**",)))  # fmt: skip
    left = ModuleFacts(0.25, _ago(26), False, (), (), (), 0, 0, 0, ())
    built = replace(layer(report), modules={"ledger/m01.py": left})
    subtitle, rows = view.files(report, built, assessments, NOW)
    assert (subtitle, len(rows)) == ("The 12 least known of 14.", 14)
    first = rows[0]
    assert (first.path, first.label, first.ai, first.last_change, first.imported_by) == (
        "m01.py", "Nobody knows", "25%", "15 Nov, not on the team", 1,
    )  # fmt: skip
    assert rows[1].path == "m02.py"
    assert rows[2].last_change == "No change by a person"


def _ago(days):
    return NOW - timedelta(days=days)
