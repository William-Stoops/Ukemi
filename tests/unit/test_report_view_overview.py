"""The overview's title and subtitle, by the first rule that applies (report-design.md, 4.1)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ukemi.application import report_view_overview as overview
from ukemi.application.report_areas import AreaLayer, AreaReport, DrillStats
from ukemi.domain.archmap import MapGraph
from ukemi.domain.areas import Area, AreaFigures
from ukemi.domain.continuity import continuity
from ukemi.domain.knowledge import State
from ukemi.domain.suggestion import Status

NOW = datetime(2026, 12, 11, tzinfo=UTC)


def area(name, *, lines=100, tried=0, proven=0, tf=2, status=Status.CONFIRMED):
    key = name.lower().replace(" ", "_") + "/"
    figures = AreaFigures(lines, (), State.FRAGILE, False, None, None, 0, 0, 1, 0, None)
    return AreaReport(
        Area(key, name, key, key.strip("/"), (key + "m.py",), (key + "**",)),
        figures, 0, continuity(tried, proven, tf, 3), frozenset(), (), frozenset(), status,
    )  # fmt: skip


def layer(*areas):
    empty = MapGraph((), (), (), (), frozenset(), 0)
    return AreaLayer(tuple(areas), empty, (), (), (), DrillStats(0, None, ()), None, None)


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
         "Git suggests that 2 of your 3 critical areas rest on one person or on no one."),
        ((area("Routing", tf=2), area("Ledger", tf=4)),
         "Git suggests that each of your 2 critical areas has 2 or more key authors on the team."),
        ((area("Risk", tf=1, status=Status.SUGGESTED),),
         "Git suggests that 1 of your 1 suggested areas rest on one person or on no one."),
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
