"""A file's view (report-design.md, section 7)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from tests.unit.area_reports import area
from ukemi.application import report_view_file as view
from ukemi.application.report_modules import Change, ModuleFacts, MonthLines
from ukemi.domain.areas import Area
from ukemi.domain.knowledge import Estimate, State
from ukemi.domain.measurement import Measurement
from ukemi.domain.priority import Assessment, Source
from ukemi.domain.suggestion import Status

PATH = "src/shop/billing/invoice.py"
TEAM_AUTHOR = datetime(2026, 7, 14, tzinfo=UTC)


def assessed(state, source=Source.ESTIMATED, *, knowers=1, remembering=1, authors=3, last=None):
    estimate = Estimate(state, knowers, remembering, last, authors)
    drilled = Measurement(2, 4, 3, 0.75, state, 25) if source is Source.MEASURED else None
    return Assessment(PATH, 480, state, source, estimate, drilled, False, 0, 0, 0.0, 0.0)


def facts(*changes, importers=(), imports=(), by=(0, 0, 0)):
    months = tuple(MonthLines(datetime(2026, m, 1, tzinfo=UTC), m, 2 * m) for m in range(7, 13))
    humans = [c.at for c in changes if c.human]
    return ModuleFacts(
        None, max(humans, default=None), True, importers, imports, months, *by, changes
    )


def change(days_after, *, human, people=0, agents=0):
    return Change(TEAM_AUTHOR + timedelta(days=days_after), human, people, agents)


@pytest.mark.parametrize(
    ("a", "expected"),
    [
        (assessed(State.NOBODY_KNOWS), "Nobody on the team knows invoice.py."),
        (assessed(State.NOBODY_KNOWS, Source.MEASURED),
         "Drills show nobody on the team knows invoice.py."),
        (assessed(State.BARELY_KNOWN),
         "People on the team changed invoice.py, but none of them wrote enough of it."),
        (assessed(State.FRAGILE), "Only one person on the team knows invoice.py."),
        (assessed(State.FRAGILE, knowers=2, remembering=0),
         "The authors of invoice.py on the team are forgetting it."),
        (assessed(State.WELL_KNOWN, knowers=3, remembering=2),
         "2 authors on the team remember invoice.py."),
        (assessed(State.FRAGILE, Source.MEASURED), "Drills show invoice.py is fragile."),
    ],
)  # fmt: skip
def test_the_title_follows_the_state_and_its_source(a, expected):
    assert view.title(a, "invoice.py") == expected


def test_a_file_is_named_by_its_path_in_the_area_when_another_has_its_name():
    billing = Area(
        "src/shop/billing/", "Billing", "billing/", "billing",
        (PATH, "src/shop/billing/v1/invoice.py", "src/shop/billing/tax.py"), ("src/shop/billing/**",),
    )  # fmt: skip
    assert view.name(billing, PATH) == "invoice.py"
    assert view.name(billing, "src/shop/billing/v1/invoice.py") == "v1/invoice.py"
    assert view.name(billing, "src/shop/billing/tax.py") == "tax.py"


def test_the_subtitle_counts_the_changes_after_the_last_team_author():
    a = assessed(State.FRAGILE, last=TEAM_AUTHOR)
    later = facts(
        change(0, human=True),  # the team author's own change is not after it
        change(3, human=False, agents=40),
        change(9, human=True, people=6),
        change(20, human=False, people=1, agents=30),
    )
    assert view.subtitle(a, later) == (
        "Since 14 July 2026, 2 of its 3 changes were written by AI agents."
    )
    assert (
        view.lines_note(a, later) == "Since 14 July 2026, people wrote 7 of the 77 changed lines."
    )
    alone = facts(change(0, human=True), change(5, human=False, agents=8))
    assert view.subtitle(a, alone) == (
        "Since 14 July 2026, its only change was written by an AI agent."
    )


def test_the_subtitle_falls_back_to_the_last_human_change_and_says_nothing_when_none_followed():
    nobody = assessed(State.NOBODY_KNOWS)
    last_human = facts(change(10, human=True, people=5))
    assert view.subtitle(nobody, last_human) is None
    assert view.lines_note(nobody, last_human) is None
    agents_only = facts(change(1, human=False), change(2, human=False))
    assert view.subtitle(nobody, agents_only) == (
        "No person has changed it: AI agents made all 2 changes."
    )
    assert view.lines_note(nobody, agents_only) is None
    assert view.subtitle(nobody, facts()) is None
    assert view.subtitle(nobody, None) is None


def test_the_chart_has_six_months_with_their_totals():
    bars = view.bars(facts())
    assert [(b.month, b.people, b.agents, b.total) for b in bars[:2]] == [
        ("Jul", 7, 14, "21"),
        ("Aug", 8, 16, "24"),
    ]
    assert len(bars) == 6
    assert view.bars(None) == ()


def test_why_ukemi_says_so_counts_authors_changes_and_drills_but_no_pass():
    a = assessed(State.FRAGILE, Source.MEASURED, knowers=1, authors=3, last=TEAM_AUTHOR)
    assert dict(view.why(a, facts(by=(4, 0, 2)))) == {
        "Authors": "3 people wrote most of it; 1 of them is on the team. The last change by "
        "one of them on the team was on 14 July 2026.",
        "Changes, last 12 months": "6 changes: 4 by AI agents, 2 by people no longer on it.",
        "Drills": "2 exercises on this file, 4 participants.",
    }
    orphan = assessed(State.NOBODY_KNOWS, knowers=0, authors=0)
    assert dict(view.why(orphan, None)) == {
        "Authors": "Nobody wrote most of it: it has no author.",
        "Changes, last 12 months": "No change in the last 12 months.",
        "Drills": "No drill on this file yet.",
    }
    single = assessed(State.FRAGILE, authors=1, last=TEAM_AUTHOR)
    assert dict(view.why(single, facts(by=(0, 1, 0))))["Authors"] == (
        "1 person wrote most of it; they are on the team. Their last change was on 14 July 2026."
    )


def test_what_depends_on_it_shows_five_files_a_side_and_the_area_s_weight():
    report = area("Billing")
    importers = tuple(f"src/shop/api/r{i}.py" for i in range(7))
    left, centre, right = view.depends(
        report, assessed(State.FRAGILE), facts(importers=importers), "invoice.py"
    )
    assert (left.heading, len(left.files), left.more) == ("Imported by 7 files", 5, "and 2 more")
    assert left.files[0] == ("src/shop/api/r0.py", "src-shop-api-r0-py")
    assert (centre.name, centre.text, centre.must_not_fail) == (
        "invoice.py",
        "Fragile. In a must-not-fail area.",
        True,
    )
    assert (right.heading, right.files) == ("It imports no file of this repository.", ())
    loose = replace(report, status=Status.SUGGESTED)
    _, centre, _ = view.depends(loose, assessed(State.FRAGILE), None, "invoice.py")
    assert (centre.text, centre.must_not_fail) == ("Fragile.", False)


def test_next_says_how_drills_weigh_the_file():
    assert view.next_line(area("Billing")) == (
        "Files in must-not-fail areas weigh three times more when ukemi drill new picks the code."
    )
    assert view.next_line(area("Billing", status=Status.NONE)) == (
        'Add "billing/**" to critical_paths if billing must not fail.'
    )


def test_the_subtitle_of_what_depends_on_it_appears_only_with_importers():
    assert view.importers_line(facts(importers=("src/a.py",)), "invoice.py") == (
        "These files import invoice.py."
    )
    assert view.importers_line(facts(), "invoice.py") is None
    assert view.importers_line(None, "invoice.py") is None


def test_the_breadcrumb_skips_an_area_that_is_the_file_itself():
    billing = area("Billing").area
    assert view.crumbs(billing, "m.py", "src/billing/m.py") == (
        ("Overview", "overview"), ("Billing", "area-billing"), ("m.py", None),
    )  # fmt: skip
    single = Area("src/__main__.py", "__main__.py", "__main__.py", "main-py",
                  ("src/__main__.py",), ("src/__main__.py",))  # fmt: skip
    assert view.crumbs(single, "__main__.py", "src/__main__.py") == (
        ("Overview", "overview"), ("__main__.py", None),
    )  # fmt: skip
