"""The report page as a file: what it must never contain (report-design.md, section 9)."""

from __future__ import annotations

import base64
import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.conftest import git
from tests.fakes import FakeHistory
from ukemi.application.report import BuildReport, ReportRequest, ReportSettings
from ukemi.application.report_page import render_page
from ukemi.application.report_svg import HATCH_TINTS, PALETTE
from ukemi.cli import app
from ukemi.domain.authorship import AuthoredCommit, ChangeKind, FileChange
from ukemi.domain.measurement import Attempt

pytestmark = pytest.mark.git

AUTHORS = ("Ada Lovelace <ada@lovelace.example>", "Grace Hopper <grace@hopper.example>")
PAIR = "Ken Thompson <ken@unix.example>"  # a co-author trailer that names no known agent
COLOURS = {*PALETTE.values(), *HATCH_TINTS}
EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿⬀-⯿]")
FORBIDDEN = {
    "gradient": re.compile(r"gradient\(|<(linear|radial)Gradient", re.IGNORECASE),
    "shadow": re.compile(r"box-shadow|text-shadow|drop-shadow|<feDropShadow"),
    "font": re.compile(r"\b(Inter|Roboto)\b"),
    "uppercase": re.compile(r"text-transform:\s*uppercase"),
    "animation": re.compile(r"@keyframes|animation|transition"),
    "cards": re.compile(r"grid-template-columns:\s*repeat\(|class=\"[^\"]*\bcard\b"),
    "cream": re.compile(
        r"\b(ivory|beige|cornsilk|linen|oldlace|seashell|floralwhite|antiquewhite|wheat)\b|rgb\(|hsl\(",
        re.IGNORECASE,
    ),
    "external": re.compile(r"https?://|<link\b|<img\b(?![^>]*src=\"data:)"),
    "arrow": re.compile("\N{RIGHTWARDS ARROW}"),
    "em dash": re.compile("\N{EM DASH}"),
    "middle dot": re.compile("\N{MIDDLE DOT}"),
}


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "shop"
    (repo / "shop").mkdir(parents=True)
    git(repo, "init", "-q", "--initial-branch=main")
    (repo / "shop/prices.py").write_text("RATE = 2\n\n\ndef price(x):\n    return x * RATE\n")
    (repo / "shop/orders.py").write_text(
        "from shop.prices import price\n\n\ndef total(xs):\n    return sum(map(price, xs))\n"
    )
    (repo / "shop/__init__.py").write_text("")
    for index, author in enumerate(AUTHORS):
        (repo / "shop/prices.py").write_text(
            f"RATE = {index + 3}\n\n\ndef price(x):\n    return x * RATE\n"
        )
        git(repo, "add", "--all")
        trailer = ("-m", f"Co-authored-by: {PAIR}") if index else ()
        git(repo, "commit", "-q", f"--author={author}", "-m", f"change {index}", *trailer)
    return repo


def test_the_page_holds_no_forbidden_pattern_and_no_identity(repo, tmp_path):
    out = tmp_path / "report.html"
    result = CliRunner().invoke(app, ["report", str(repo), "--out", str(out)])
    assert result.exit_code == 0, result.output
    # Nothing is confirmed in critical_paths: the command calls suggestions suggestions.
    assert re.search(r"wrote .*: \d+ areas?, \d+ suggested as must not fail\n", result.output)
    assert f"\n  {PAIR}\n" in result.output  # for the person who runs it, never on the page
    page = out.read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>")
    visible = re.sub(r"<!--.*?-->", "", page, flags=re.DOTALL)  # the font licence comment
    found = {name for name, pattern in FORBIDDEN.items() if pattern.search(visible)}
    assert found == set()
    assert not EMOJI.search(page)
    assert set(re.findall(r"#[0-9a-fA-F]{3,8}\b", visible)) <= COLOURS
    radii = re.findall(r"border-radius:\s*(\d+)|\br[xy]=\"(\d+)", visible)
    assert all(int(px or 0) <= 4 for pair in radii for px in pair)
    assert "Commit trailers name 1 co-author not on the list of known AI agents" in page
    for author in (*AUTHORS, PAIR):
        name, email = author[:-1].split(" <")
        assert name not in page
        assert email not in page
        assert name.split()[-1] not in page


def test_the_policy_pins_the_only_style_and_script(repo, tmp_path):
    out = tmp_path / "report.html"
    CliRunner().invoke(app, ["report", str(repo), "--out", str(out)])
    page = out.read_text(encoding="utf-8")
    (style,) = re.findall(r"<style>(.*?)</style>", page, flags=re.DOTALL)
    (script,) = re.findall(r"<script>(.*?)</script>", page, flags=re.DOTALL)
    policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page).group(1)
    assert policy == (
        f"default-src &#39;none&#39;; style-src &#39;sha256-{_digest(style)}&#39;; "
        f"script-src &#39;sha256-{_digest(script)}&#39;; font-src data:; img-src data:; "
        "base-uri &#39;none&#39;; form-action &#39;none&#39;"
    )
    assert " style=" not in page  # an inline style attribute would need 'unsafe-inline'
    assert not re.search(r"\son[a-z]+=", page)  # nor inline event handlers
    assert "font-variant-numeric:tabular-nums" in style
    assert "data:font/woff2;base64," in style


def test_drill_logins_never_reach_the_page_and_the_output_is_stable():
    now = datetime(2026, 12, 11, 12, tzinfo=UTC)
    created = FileChange("pkg/a.py", ChangeKind.ADDED, 5, 0)
    commit = AuthoredCommit("s1", now, "Ada", "ada@x.io", (), (created,))
    history = FakeHistory(
        (commit,), {"HEAD": {"pkg/a.py": "A = 1\n"}, "s1": {"pkg/a.py": "A = 1\n"}}
    )
    logins = ("zed-the-tester", "yan-the-tester", "xia-the-tester")
    attempts = tuple(Attempt("pkg/a.py", login, "2026-W50-a1b2", True, now, 30) for login in logins)
    request = ReportRequest(Path("/repo"), "pkg", ReportSettings(), None, attempts, now)
    built = BuildReport(history).execute(request)
    page = render_page(built, "1.0")
    assert not [login for login in logins if login in page]
    assert render_page(built, "1.0") == page
    assert "3 of 3" in page  # the measurement is there, its people are not


def test_no_count_of_passes_shows_for_fewer_than_3_participants():
    now = datetime(2026, 12, 11, 12, tzinfo=UTC)
    created = FileChange("pkg/a.py", ChangeKind.ADDED, 5, 0)
    commit = AuthoredCommit("s1", now, "Ada", "ada@x.io", (), (created,))
    history = FakeHistory(
        (commit,), {"HEAD": {"pkg/a.py": "A = 1\n"}, "s1": {"pkg/a.py": "A = 1\n"}}
    )
    attempts = tuple(
        Attempt("pkg/a.py", login, "2026-W50-a1b2", passed, now, 30)
        for login, passed in (("zed", True), ("yan", False))
    )
    request = ReportRequest(Path("/repo"), "pkg", ReportSettings(), None, attempts, now)
    page = render_page(BuildReport(history).execute(request), "1.0")
    assert "Fewer than 3 drilled" in page
    assert not re.search(r"\b[0-2] of 2\b", page)
    assert "1 passed" not in page


def test_without_a_configuration_the_src_layout_is_found_as_ukemi_init_finds_it(tmp_path):
    # Regression: the report took "." as the only source, so `src/pkg/a.py` was named
    # `src.pkg.a`, and `from pkg.b import B` resolved to nothing: the graph had no link.
    repo = tmp_path / "lib"
    (repo / "src/pkg").mkdir(parents=True)
    git(repo, "init", "-q", "--initial-branch=main")
    (repo / "src/pkg/__init__.py").write_text("")
    (repo / "src/pkg/a.py").write_text("from pkg.b import B\n\n\ndef f():\n    return B\n")
    (repo / "src/pkg/b.py").write_text("B = 1\nC = 2\n")
    git(repo, "add", "--all")
    git(repo, "commit", "-q", f"--author={AUTHORS[0]}", "-m", "start")
    out = tmp_path / "report.html"
    result = CliRunner().invoke(app, ["report", str(repo), "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert "sources: src (the src layout, no .ukemi.yml)" in result.output
    assert "Imported by 1 file" in out.read_text(encoding="utf-8")  # src/pkg/b.py, by a.py


def test_without_a_configuration_or_a_layout_the_report_keeps_the_whole_repository(tmp_path):
    repo = tmp_path / "loose"
    repo.mkdir()
    git(repo, "init", "-q", "--initial-branch=main")
    (repo / "tool.py").write_text("X = 1\n")
    git(repo, "add", "--all")
    git(repo, "commit", "-q", f"--author={AUTHORS[0]}", "-m", "start")
    out = tmp_path / "report.html"
    result = CliRunner().invoke(app, ["report", str(repo), "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert "sources: . (no layout found, no .ukemi.yml)" in result.output
    assert ": 1 area, " in result.output
    assert "tool.py" in out.read_text(encoding="utf-8")


def _digest(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def test_a_page_of_2000_modules_weighs_under_5_mb():
    # report-design.md, section 1: the target, on a synthetic repository of 2 000 modules.
    now = datetime(2026, 12, 11, 12, tzinfo=UTC)
    tree = {
        f"big/pkg{p}/mod{m}.py": f"from big.pkg{(p + 1) % 20} import mod{(m + 1) % 100}\n\n\n"
        "def f(x):\n    return x + 1\n"
        for p in range(20)
        for m in range(100)
    }
    created = tuple(FileChange(path, ChangeKind.ADDED, 5, 0) for path in tree)
    commit = AuthoredCommit("s1", now, "Ada", "ada@x.io", (), created)
    history = FakeHistory((commit,), {"HEAD": tree, "s1": tree})
    request = ReportRequest(Path("/repo"), "big", ReportSettings(), None, (), now)
    page = render_page(BuildReport(history).execute(request), "1.0")
    assert page.count('class="view file"') == 2000
    assert len(page.encode("utf-8")) < 5_000_000
