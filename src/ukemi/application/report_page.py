"""The report as one HTML file, with no network request (report-design.md, section 1).

Each view is a section the URL's fragment opens (ADR-016). The texts come from the view models,
the shapes from report_svg.py and report_map_svg.py; this module gathers them for the template
and renders it.

The page is rendered from Jinja2 templates with autoescaping, so every path read from the
repository is escaped. The only unescaped content is the page's own style and script, written by
Ukemi and pinned by their SHA-256 hashes in the Content Security Policy; the font is embedded as
a data URI.
"""

from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass
from importlib.resources import files
from typing import TYPE_CHECKING, Final

from jinja2 import Environment, PackageLoader, StrictUndefined

from ukemi.application import report_view_area as area_view
from ukemi.application import report_view_board as board
from ukemi.application import report_view_file as file_view
from ukemi.application import report_view_map as map_view
from ukemi.application import report_view_overview as overview
from ukemi.application import report_view_tables as tables
from ukemi.application.report_map_svg import MapDrawing, map_drawing
from ukemi.application.report_svg import (
    CURVE_NARROW,
    CURVE_WIDE,
    GREY_HATCH,
    HATCHES,
    PALETTE,
    STATE_FILL,
    STATE_KEYS,
    STATE_ORDER,
    ChartAxis,
    CurveView,
    MonthChart,
    TimelineView,
    ai_bar,
    balls,
    chart_axis,
    curve_view,
    figure,
    month_chart,
    state_bar,
    timeline_view,
)
from ukemi.domain.continuity import Verdict

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from ukemi.application.report import Report
    from ukemi.application.report_areas import AreaLayer, AreaReport
    from ukemi.domain.priority import Assessment

_ASSETS: Final = files("ukemi") / "templates" / "report"
_FONT: Final = "fonts/atkinson-hyperlegible-next-latin-wght-normal.woff2"
_FONT_PLACEHOLDER: Final = "@FONT@"
_LICENCE_END: Final = "-->"
_BETWEEN_TAGS: Final = re.compile(r">\n+<")
VERDICT_FILL: Final = {
    Verdict.HOLDS: PALETTE["BLUE"],
    Verdict.ONE: PALETTE["AMBER"],
    Verdict.NOBODY: PALETTE["RED"],
}
_ENV: Final = Environment(
    loader=PackageLoader("ukemi", "templates/report"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
TEXTS: Final = {
    "table_subtitle": tables.SUBTITLE,
    "footer": tables.FOOTER,
    "map_subtitle": map_view.SUBTITLE,
    "map_heading": map_view.HEADING,
    "narrow": map_view.NARROW,
    "found_subtitle": map_view.FOUND_SUBTITLE,
    "decides": map_view.DECIDES,
}
_ENV.globals.update(
    T=TEXTS,
    LEGEND=map_view.LEGEND,
    SIGNALS=map_view.SIGNALS,
    STATE_LABELS=tables.STATE_LABELS,
    STATE_ORDER=STATE_ORDER,
    C=PALETTE,
    STATE_FILL=STATE_FILL,
    STATE_KEYS=STATE_KEYS,
    VERDICT_FILL=VERDICT_FILL,
    HATCHES=HATCHES,
    GREY_HATCH=GREY_HATCH,
    state_bar=state_bar,
    ai_bar=ai_bar,
)


@dataclass(frozen=True, slots=True)
class OverviewPage:
    """The overview (section 4)."""

    title: str
    subtitle: str
    heading: str | None  # None without a dashboard
    note: str | None
    columns: tuple[board.Column, ...]
    more: str | None
    figures: tuple[tuple[str, bool], ...]
    needs: tuple[board.Need, ...]
    recent: tuple[tuple[str, str], ...]
    table_title: str
    rows: tuple[tables.AreaRow, ...]
    others: tuple[tables.AreaRow, ...]
    files: tuple[tables.FileRow, ...]
    curve: CurveView
    narrow_curve: CurveView
    method: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AreaPage:
    """One area's view (section 5)."""

    report: AreaReport
    title: str
    subtitle: str
    band: area_view.Band
    band_fill: str
    slot_stroke: str
    drills: tuple[area_view.Drill, ...]
    timeline: TimelineView
    steps: tuple[tuple[str, str], ...]
    why_heading: str
    why: tuple[tuple[str, str], ...]
    files_subtitle: str
    files: tuple[area_view.FileRow, ...]


@dataclass(frozen=True, slots=True)
class FilePage:
    """One file's view (section 7)."""

    path: str
    slug: str
    name: str
    area: AreaReport
    crumbs: tuple[tuple[str, str | None], ...]
    title: str
    subtitle: str | None
    chart: MonthChart
    bars: tuple[file_view.Bar, ...]
    lines_note: str | None
    why: tuple[tuple[str, str], ...]
    importers_line: str | None
    importers: file_view.Neighbours
    centre: file_view.Centre
    imports: file_view.Neighbours
    next: str


@dataclass(frozen=True, slots=True)
class MapPage:
    """The architecture view (section 6)."""

    title: str
    note: str | None
    drawing: MapDrawing | None
    links: tuple[str, ...]
    found: tuple[map_view.FoundRow, ...]


@dataclass(frozen=True, slots=True)
class Page:
    """Everything the template shows, already worded and laid out."""

    repo: str
    header: str
    axis: ChartAxis  # the months under every file's chart, drawn once
    overview: OverviewPage
    map: MapPage
    areas: tuple[AreaPage, ...]
    files: tuple[FilePage, ...]


def page_view(report: Report, version: str) -> Page:
    """Word and lay out every view of the report."""
    layer = report.layer
    if layer is None:
        raise ValueError("the report has no area layer")
    assessments = {a.path: a for a in report.assessments}
    area_of = {m: r for r in layer.areas for m in r.area.modules}
    return Page(
        report.name,
        tables.header(report.name, report.team_size, report.now),
        chart_axis(report.now),
        _overview(report, layer, version),
        MapPage(
            map_view.title(layer),
            map_view.note(layer),
            map_drawing(layer),
            map_view.links(layer),
            map_view.found(layer, report.now),
        ),
        tuple(_area(r, layer, assessments, report.now) for r in layer.areas),
        tuple(_file(a, area_of[a.path], layer) for a in report.assessments if a.path in area_of),
    )


def _overview(report: Report, layer: AreaLayer, version: str) -> OverviewPage:
    columns, more = board.columns(layer)
    shown = bool(layer.dashboard)
    return OverviewPage(
        title=overview.title(layer, report.name),
        subtitle=overview.subtitle(layer),
        heading=board.heading(layer) if shown else None,
        note=board.note(layer) if shown else None,
        columns=columns,
        more=more,
        figures=board.figures(layer),
        needs=board.needs(layer),
        recent=board.last_30_days(layer, report.now),
        table_title=tables.table_title(layer),
        rows=tables.rows(layer.dashboard, report.now),
        others=tables.rows(tables.other_areas(layer), report.now),
        files=tables.files(report, layer),
        curve=curve_view(report.months, CURVE_WIDE),
        narrow_curve=curve_view(report.months, CURVE_NARROW),
        method=tables.method(report, version),
    )


def _area(
    report: AreaReport, layer: AreaLayer, assessments: Mapping[str, Assessment], now: datetime
) -> AreaPage:
    c = report.continuity
    drills = area_view.timeline(report, layer, now)
    subtitle, rows = area_view.files(report, layer, assessments, now)
    heading, blocks = area_view.why(report)
    slot = PALETTE["RED"] if c.proven == 0 else PALETTE["AMBER_STROKE"]
    return AreaPage(
        report=report,
        title=area_view.title(report),
        subtitle=area_view.subtitle(report),
        band=area_view.band(report),
        band_fill=VERDICT_FILL[c.verdict],
        slot_stroke=slot if c.verdict is not Verdict.HOLDS else PALETTE["LINE"],
        drills=drills,
        timeline=timeline_view([d.day for d in drills], now, area_view.TIMELINE_MONTHS),
        steps=area_view.next_steps(report),
        why_heading=heading,
        why=blocks,
        files_subtitle=subtitle,
        files=rows,
    )


def _file(a: Assessment, report: AreaReport, layer: AreaLayer) -> FilePage:
    facts = layer.modules.get(a.path)
    name = file_view.name(report.area, a.path)
    bars = file_view.bars(facts)
    importers, centre, imports = file_view.depends(report, a, facts, name)
    return FilePage(
        path=a.path,
        slug=tables.module_slug(a.path),
        name=name,
        area=report,
        crumbs=file_view.crumbs(report.area, name, a.path),
        title=file_view.title(a, name),
        subtitle=file_view.subtitle(a, facts),
        chart=month_chart(bars),
        bars=bars,
        lines_note=file_view.lines_note(a, facts),
        why=file_view.why(a, facts),
        importers_line=file_view.importers_line(facts, name),
        importers=importers,
        centre=centre,
        imports=imports,
        next=file_view.next_line(report),
    )


def render_page(report: Report, version: str) -> str:
    """The HTML of the report: the same report and version always give the same bytes."""
    font = base64.b64encode((_ASSETS / _FONT).read_bytes()).decode("ascii")
    stylesheet = (_ASSETS / "style.css").read_text(encoding="utf-8").strip()
    style = stylesheet.replace(_FONT_PLACEHOLDER, font)
    script = (_ASSETS / "script.js").read_text(encoding="utf-8").strip()
    licence = (_ASSETS / "fonts" / "OFL.txt").read_text(encoding="utf-8").strip()
    if _LICENCE_END in licence:  # it goes inside an HTML comment
        raise ValueError("the font licence would close its HTML comment")
    policy = (
        f"default-src 'none'; style-src '{_sha256(style)}'; script-src '{_sha256(script)}'; "
        "font-src data:; img-src data:; base-uri 'none'; form-action 'none'"
    )
    template = _ENV.get_template("page.html.j2")
    page = template.render(
        page=page_view(report, version),
        balls=balls(),
        figures=(figure(13), figure(24), figure(34)),
        style=style,
        script=script,
        csp=policy,
        licence=licence,
    )
    return _without_breaks_between_tags(page)


def _without_breaks_between_tags(page: str) -> str:
    """The page with no line break between two tags of its views, which nothing displays.

    Only `<main>` changes: the style and script keep the bytes their hashes pin, and the
    font licence its lines. Inside `<main>`, text is escaped, so `<main>` cannot appear in it.
    """
    head, rest = page.split("<main>", 1)
    views, tail = rest.split("</main>", 1)
    return f"{head}<main>{_BETWEEN_TAGS.sub('><', views)}</main>{tail}"


def _number(value: float) -> str:
    """A coordinate without trailing zeros: 35, 26.5, 12.25."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _sha256(text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return "sha256-" + base64.b64encode(digest).decode("ascii")


_ENV.filters["num"] = _number
