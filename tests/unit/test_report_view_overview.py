"""The overview's title and subtitle, by the first rule that applies (report-design.md, 4.1)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from tests.unit.area_reports import area, layer
from ukemi.application import report_view_overview as overview
from ukemi.domain.areas import Shadowed
from ukemi.domain.suggestion import Status

ROUTING = area("Order routing", lines=900, tried=4, proven=0)
LEDGER = area("Ledger", tried=3, proven=1)
AUTH = area("Authentication", tried=6, proven=2)
API = area("API gateway", lines=50, tried=3, proven=0)


@pytest.mark.parametrize(
    ("areas", "expected"),
    [
        ((), "Ukemi found no area that must not fail in desk."),
        ((area("Reporting", status=Status.NONE),), "Ukemi found no area that must not fail in desk."),
        ((ROUTING, LEDGER, AUTH),
         "Nobody has proven they can work on order routing, and ledger rests on one person."),
        ((ROUTING, API), "Nobody has proven they can work on order routing or API gateway."),
        ((ROUTING, API, area("Risk", tried=5, proven=0), LEDGER, area("Fees", tried=4, proven=1)),
         "Nobody has proven they can work on 3 critical areas, and 2 more rest on one person."),
        ((LEDGER, AUTH), "Ledger rests on one proven person."),
        ((LEDGER, area("Fees", tried=4, proven=1)), "2 critical areas rest on one proven person each."),
        ((AUTH, area("Payments", tried=6, proven=5)), "Every critical area has 2 or more proven people."),
        ((AUTH, area("Payments")), "Every critical area measured so far has 2 or more proven people."),
        ((area("Routing", tf=0), area("Ledger", tf=1), area("Auth", tf=2)),
         "Git suggests that 2 of the 3 critical areas rest on one person or on no one."),
        ((area("Routing", tf=2), area("Ledger", tf=4)),
         "Git suggests that each of the 2 critical areas has 2 or more key authors on the team."),
        ((area("Routing", tf=0, status=Status.SUGGESTED), area("Ledger", tf=1, status=Status.SUGGESTED)),
         "Git suggests that all 2 suggested areas rest on one person or on no one."),
        ((area("Risk", tf=1, status=Status.SUGGESTED),),
         "Git suggests that the suggested area rests on one person or on no one."),
        ((area("Risk", tf=3),), "Git suggests that the critical area has 2 or more key authors on the team."),
    ],
)  # fmt: skip
def test_the_title_is_the_first_rule_that_applies(areas, expected):
    assert overview.title(layer(*areas), "desk") == expected


def test_suggested_areas_lead_only_when_none_is_confirmed():
    built = layer(area("Ledger", tried=3, proven=1), area("Risk", tried=3, status=Status.SUGGESTED))
    assert [r.area.name for r in built.dashboard] == ["Ledger"]
    assert overview.noun(built) == "critical areas"


@pytest.mark.parametrize(
    ("areas", "expected"),
    [
        ((), overview.NO_AREA),
        ((AUTH, LEDGER), overview.ALL_MEASURED),
        ((AUTH, area("Payments")), f"{overview.ALL_MEASURED} {overview.GREY}"),
        ((area("Payments"),), overview.NONE_MEASURED),
    ],
)
def test_the_subtitle_says_what_the_figures_are(areas, expected):
    assert overview.subtitle(layer(*areas)) == expected


def test_the_command_counts_the_areas_what_must_not_fail_and_what_holds():
    built = layer(ROUTING, LEDGER, AUTH, area("Docs", status=Status.NONE))
    assert overview.summary(built) == "4 areas, 3 must not fail, 1 of them hold"
    suggested = layer(area("Docs", status=Status.SUGGESTED), area("Api", status=Status.SUGGESTED))
    assert overview.summary(suggested) == "2 areas, 2 suggested as must not fail"


def test_the_command_names_unmatched_areas_and_shadowed_globs():
    built = replace(
        layer(LEDGER), unmatched=("Billing",), shadowed=(Shadowed("Risk", "src/desk/**", "Ledger"),)
    )
    assert overview.declaration_warnings(built) == (
        'area "Billing" in .ukemi.yml matches no module: it is left off the page',
        'area "Risk": "src/desk/**" also covers modules of "Ledger", declared before it, which '
        "keeps them",
    )
