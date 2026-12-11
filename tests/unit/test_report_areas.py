"""The area layer of the report, on a scripted history (knowledge-model.md, 12)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from tests.fakes import FakeHistory
from ukemi.application import report_view_tables as tables
from ukemi.application.report import BuildReport, ReportRequest, ReportSettings
from ukemi.application.report_areas import drill_stats
from ukemi.domain.areas import Area
from ukemi.domain.authorship import AuthoredCommit, ChangeKind, FileChange
from ukemi.domain.continuity import Verdict
from ukemi.domain.measurement import Attempt
from ukemi.domain.signals import EntryKind
from ukemi.domain.suggestion import Signal, Status

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
TREE = {
    "pyproject.toml": '[project]\nname = "desk"\n[project.scripts]\ndesk = "desk.cli:main"\n',
    "src/desk/__init__.py": "",
    "src/desk/api/routes.py": (
        "from desk.routing.matcher import match\nfrom desk.shared.money import cents\n\n"
        "@router.post('/orders')\ndef place(order):\n    return match(cents(order))\n"
    ),
    "src/desk/routing/matcher.py": (
        "from desk.ledger.book import post\nfrom desk.shared.money import cents\n\n"
        "def match(order):\n    return post(cents(order))\n"
    ),
    "src/desk/ledger/book.py": (
        "import psycopg\nfrom desk.shared.money import cents\n\n"
        "def post(entry):\n    return psycopg.connect(cents(entry))\n"
    ),
    "src/desk/shared/money.py": "def cents(value):\n    return round(value * 100)\n",
    "src/desk/cli.py": "from desk.shared.money import cents\n\ndef main():\n    return cents(1)\n",
}
MODULES = [path for path in TREE if path.endswith(".py") and not path.endswith("__init__.py")]


def commit(days, path, subject="change", kind=ChangeKind.MODIFIED):
    change = FileChange(path, kind, 3, 0)
    when = NOW - timedelta(days=days)
    return AuthoredCommit(f"c{days}{path}", when, "ann", "ann@x.io", (), (change,), None, subject)


COMMITS = (
    *(commit(200, path, "start", ChangeKind.ADDED) for path in MODULES),
    commit(40, "src/desk/routing/matcher.py", "fix: round the price"),
    commit(20, "src/desk/routing/matcher.py", 'Revert "faster matching"'),
)


def layer():
    history = FakeHistory(COMMITS, {"HEAD": TREE} | {c.sha: TREE for c in COMMITS})
    settings = ReportSettings(sources=("src",), critical_paths=("src/desk/ledger/**",))
    request = ReportRequest(Path("/repo"), "desk", settings, None, (), NOW)
    report = BuildReport(history).execute(request)
    assert report.layer is not None
    return report.layer


def test_each_area_gets_its_signals_and_status():
    by_key = {r.area.key: r for r in layer().areas}
    assert set(by_key) == {
        "src/desk/api/", "src/desk/routing/", "src/desk/ledger/", "src/desk/shared/",
        "src/desk/cli.py",
    }  # fmt: skip
    ledger, routing = by_key["src/desk/ledger/"], by_key["src/desk/routing/"]
    assert ledger.status is Status.CONFIRMED
    assert ledger.touched == (("Database", ("psycopg",)),)
    assert routing.fixes_90 == 2
    assert routing.signals == {Signal.BREAKS_OFTEN, Signal.REQUESTS}  # called by the API route
    assert routing.status is Status.SUGGESTED
    assert by_key["src/desk/api/"].entry_kinds == {EntryKind.HTTP}
    assert by_key["src/desk/cli.py"].entry_kinds == {EntryKind.CLI}  # by [project.scripts]
    assert Signal.REQUESTS not in by_key["src/desk/shared/"].signals  # a shared library


def test_the_map_leaves_the_shared_library_out_and_marks_the_path_from_the_entry():
    built = layer()
    assert built.shared == ("Shared",)
    assert set(built.map.areas) == {"src/desk/api/", "src/desk/routing/", "src/desk/ledger/"}
    assert built.map.dark == {
        ("src/desk/api/", "src/desk/routing/"),
        ("src/desk/routing/", "src/desk/ledger/"),
        ("src/desk/ledger/", "Database"),
    }


def test_without_a_drill_every_verdict_is_an_estimate_the_riskiest_first():
    areas = layer().areas
    assert all(not r.continuity.measured for r in areas)
    assert all(r.continuity.verdict is Verdict.ONE for r in areas)  # ann wrote everything
    assert [r.figures.lines for r in areas] == sorted(
        (r.figures.lines for r in areas), reverse=True
    )


def test_drill_figures_count_people_minutes_and_recent_drills():
    routing = Area("r/", "Routing", "r/", "routing", ("r/m.py",), ("r/**",))
    attempts = [
        Attempt("r/m.py", "ann", "e1", False, _day(40), 30),
        Attempt("r/m.py", "ann", "e1", True, _day(39), 25),  # her last attempt on e1
        Attempt("r/m.py", "bo", "e1", False, _day(38), None),
        Attempt("r/m.py", "cy", "e2", True, _day(10), 20),
        Attempt("r/m.py", "dan", "e2", False, _day(9), 15),
        Attempt("r/m.py", "eve", "e0", True, _day(120), 50),  # outside 90 days
    ]
    stats = drill_stats(attempts, {"r/m.py": routing}, NOW)
    assert (stats.people_90, stats.minutes_90) == (4, 25 + 20 + 15)
    assert [(d.day, d.area.name, d.people) for d in stats.recent] == [(_day(10), "Routing", 2)]


def _day(n):
    return NOW - timedelta(days=n)


def test_the_file_list_and_the_method_come_from_the_whole_report():
    history = FakeHistory(COMMITS, {"HEAD": TREE} | {c.sha: TREE for c in COMMITS})
    settings = ReportSettings(sources=("src",), critical_paths=("src/desk/ledger/**",))
    report = BuildReport(history).execute(
        ReportRequest(Path("/repo"), "desk", settings, None, (), NOW)
    )
    assert report.layer is not None
    files = tables.files(report, report.layer)
    assert [f.path for f in files] == sorted(MODULES)
    assert {f.path: f.area for f in files}["src/desk/ledger/book.py"] == "Ledger"
    paragraphs = tables.method(report, "1.0")
    assert paragraphs[0].startswith("An area is a top-level package of your code")
    assert "computed exactly up to 3 people" in paragraphs[3]
    assert paragraphs[-1].startswith("Generated by Ukemi 1.0 on 11 December 2026.")
