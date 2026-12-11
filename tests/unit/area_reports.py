"""Area reports and layers to test the views with, without git or drills."""

from __future__ import annotations

from datetime import UTC, datetime

from ukemi.application.report_areas import AreaLayer, AreaReport, DrillStats
from ukemi.domain.archmap import MapGraph
from ukemi.domain.areas import Area, AreaFigures
from ukemi.domain.continuity import continuity
from ukemi.domain.knowledge import State
from ukemi.domain.suggestion import Status

NOW = datetime(2026, 12, 11, tzinfo=UTC)


def area(name, *, lines=100, tried=0, proven=0, tf=2, status=Status.CONFIRMED, former=0):
    key = name.lower().replace(" ", "_") + "/"
    figures = AreaFigures(lines, (), State.FRAGILE, False, None, None, 0, 0, 1, former, None)
    return AreaReport(
        Area(key, name, key, key.strip("/"), (key + "m.py",), (key + "**",)),
        figures, 0, continuity(tried, proven, tf, 3), frozenset(), (), frozenset(), status,
    )  # fmt: skip


def layer(*areas, drills=None, share=None, share_t3=None):
    empty = MapGraph((), (), (), (), frozenset(), 0)
    stats = drills or DrillStats(0, None, ())
    return AreaLayer(tuple(areas), empty, (), (), (), stats, share, share_t3, {})
