"""The report as one HTML file, with no network request (report-design.md, sections 1 to 4).

The page is rendered from a Jinja2 template with autoescaping, so every path read from the
repository is escaped. The only unescaped content is the page's own style and script, written by
Ukemi and pinned by their SHA-256 hashes in the Content Security Policy; the font is embedded as
a data URI.
"""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from importlib.resources import files
from typing import TYPE_CHECKING, Final

from jinja2 import Environment, PackageLoader, StrictUndefined

from ukemi.application import report_view as view
from ukemi.application.report_svg import (
    CURVE_NARROW,
    CURVE_WIDE,
    LABEL_BAND,
    LABEL_SIZE,
    TALL,
    WIDE,
    CurveView,
    MapView,
    curve_view,
    map_view,
)

if TYPE_CHECKING:
    from ukemi.application.report import Report

_ASSETS: Final = files("ukemi") / "templates" / "report"
_FONT: Final = "fonts/atkinson-hyperlegible-next-latin-wght-normal.woff2"
_FONT_PLACEHOLDER: Final = "@FONT@"
_LICENCE_END: Final = "-->"
_ENV: Final = Environment(
    loader=PackageLoader("ukemi", "templates/report"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


@dataclass(frozen=True, slots=True)
class PageView:
    """Everything the template shows, already worded and laid out."""

    tab_title: str
    context: str
    title: str
    source: str
    wide: MapView
    tall: MapView
    legend: tuple[str, ...]
    reasons: tuple[view.Reason, ...]
    nothing: str
    drills: tuple[view.DrillRow, ...]
    no_drill: str
    curve: CurveView
    narrow_curve: CurveView
    modules: tuple[view.ModuleRow, ...]
    explanation: tuple[str, ...]
    label_size: float = LABEL_SIZE
    label_band: float = LABEL_BAND


def page_view(report: Report, version: str) -> PageView:
    """Word and lay out the report."""
    return PageView(
        tab_title=view.tab_title(report),
        context=view.context_line(report),
        title=view.title(report),
        source=view.source_line(report),
        wide=map_view(report.assessments, WIDE),
        tall=map_view(report.assessments, TALL),
        legend=view.LEGEND,
        reasons=view.reasons(report),
        nothing=view.NOTHING_STANDS_OUT,
        drills=view.drill_rows(report),
        no_drill=view.NO_DRILL,
        curve=curve_view(report.months, CURVE_WIDE),
        narrow_curve=curve_view(report.months, CURVE_NARROW),
        modules=view.module_rows(report),
        explanation=view.explanation(report, version),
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
    return template.render(
        page=page_view(report, version), style=style, script=script, csp=policy, licence=licence
    )


def _sha256(text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return "sha256-" + base64.b64encode(digest).decode("ascii")
