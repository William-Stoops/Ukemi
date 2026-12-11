"""``BuildReport`` on a scripted history, and the attempts a drill contributes."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tests.fakes import FakeHistory
from ukemi.application.drill import Judgment, ParticipantClock, Timeline
from ukemi.application.drill_answer import Survey
from ukemi.application.report import BuildReport, ReportRequest, ReportSettings, drill_attempts
from ukemi.config import parse_config
from ukemi.contracts.records import ResultRecord
from ukemi.domain.areas import DeclaredArea
from ukemi.domain.authorship import AuthoredCommit, ChangeKind, FileChange
from ukemi.domain.knowledge import State
from ukemi.domain.measurement import Attempt
from ukemi.domain.models import ExerciseType
from ukemi.domain.priority import Source
from ukemi.domain.team import parse_team

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
DEFAULTS = ReportSettings()
CLAUDE = "Claude <noreply@anthropic.com>"
CODE = "import pkg.b\n\n\ndef f():\n    return 1\n"
HEAD_TREE = {
    "pkg/a.py": CODE,
    "pkg/b.py": "X = 1\nY = 2\n",
    "pkg/__init__.py": "",
    "tests/test_a.py": "def test_a():\n    pass\n",
    "docs/conf.py": "project = 'x'\n",
    "README.md": "# pkg\n",
}


def commit(days_ago, who, *changes, trailer=None, sha=None):
    files = tuple(FileChange(path, kind, 3, 0) for path, kind in changes)
    when = NOW - timedelta(days=days_ago)
    co = (trailer,) if trailer else ()
    return AuthoredCommit(sha or f"c{days_ago}{who}", when, who, f"{who}@x.io", co, files)


COMMITS = (
    commit(200, "alice", ("pkg/a.py", ChangeKind.ADDED), ("pkg/b.py", ChangeKind.ADDED), sha="s1"),
    commit(20, "bob", ("pkg/a.py", ChangeKind.MODIFIED)),
    commit(10, "bob", ("pkg/a.py", ChangeKind.MODIFIED)),
    commit(5, "carol", ("pkg/b.py", ChangeKind.MODIFIED), trailer=CLAUDE, sha="s9"),
)


def build(attempts=(), members=None, now=NOW, settings=DEFAULTS):
    trees = {"HEAD": HEAD_TREE, "s1": {"pkg/a.py": CODE, "pkg/b.py": "X = 1\n"}}
    trees |= {commit.sha: HEAD_TREE for commit in COMMITS[1:]}
    history = FakeHistory(COMMITS, trees)
    request = ReportRequest(Path("/repo"), "pkg", settings, members, attempts, now)
    return BuildReport(history).execute(request)


def test_modules_are_sources_that_are_neither_tests_nor_excluded():
    report = build()
    assert [a.path for a in report.assessments] == ["pkg/a.py", "pkg/b.py"]
    assert {a.path: a.lines for a in report.assessments} == {"pkg/a.py": 3, "pkg/b.py": 2}


def test_git_alone_gives_estimates_importance_and_the_twelve_months():
    report = build()
    a, b = report.assessments
    assert (a.state, a.source) == (State.FRAGILE, Source.ESTIMATED)
    assert (a.estimate.knowers, a.estimate.remembering) == (2, 1)  # alice forgets, bob remembers
    assert (b.state, b.estimate.knowers) == (State.FRAGILE, 1)  # alice, carol's change an agent's
    assert (b.fan_in, b.churn, a.churn) == (1, 1, 2)
    assert [x.path for x in report.look_first] == ["pkg/b.py", "pkg/a.py"]
    assert report.team_size == 2  # bob and alice changed code by hand in the last year
    assert (report.team_from_file, report.drilled_modules, report.measured_modules) == (
        False,
        0,
        0,
    )
    assert len(report.months) == 12
    assert report.months[-1] == (NOW, 0.0)
    assert report.months[0][1] is None  # January: no commit yet
    assert report.unknown_co_authors == ()  # carol's trailer names Claude


def test_trailers_that_name_no_known_agent_are_kept_for_the_command():
    report = build(settings=ReportSettings(known_agents=("Copilot",)))
    assert report.unknown_co_authors == (CLAUDE,)


def test_a_measured_module_takes_the_measured_state():
    passed = [Attempt("pkg/b.py", p, "2026-W50-a1b2", True, NOW, 20) for p in ("x", "y", "z")]
    report = build(tuple(passed))
    b = report.assessments[1]
    assert (b.state, b.source, b.measurement.participants) == (State.WELL_KNOWN, Source.MEASURED, 3)
    assert (report.drilled_modules, report.measured_modules) == (1, 1)
    assert report.share == pytest.approx(2 / 5)


def test_a_team_file_sets_the_team():
    report = build(members=parse_team("bob@x.io\ncarol@x.io\ndan@x.io"))
    assert (report.team_size, report.team_from_file) == (3, True)
    assert report.assessments[0].estimate.knowers == 1  # bob


def record(outcome, judged_at):
    payload = {
        "exercise_id": "2026-W50-a1b2", "module": "pkg/a.py", "type": "change_request",
        "difficulty": "medium", "participant": "hmac:" + "a" * 16, "attempt": 1,
        "head_sha": "0" * 40, "outcome": outcome, "reason": None, "hidden_passed": 3,
        "hidden_total": 4, "regressions": 0, "duration_min": 30,
        "judged_at": judged_at.isoformat(),
    }  # fmt: skip
    return ResultRecord.model_validate_json(json.dumps(payload))


def test_a_drill_gives_its_judged_attempts_except_with_an_assistant():
    class Exercise:
        id, module, type = "2026-W50-a1b2", "pkg/a.py", ExerciseType.CHANGE_REQUEST
        title = "Round prices half up"

    opened = NOW - timedelta(hours=2)
    clock = ParticipantClock(opened, opened + timedelta(minutes=38, seconds=40))
    judged = Judgment(record("passed", NOW), timedelta(hours=2), True, clock)
    late = Judgment(record("not_judged", NOW), timedelta(hours=3))
    helped = Survey(minutes=30, clarity=4, again=True, assistant=True, comment="")
    timelines = [
        Timeline("Ann", opened, (judged, late), remote=True),
        Timeline("bo", opened, (judged,), remote=True, survey=helped),
    ]
    (attempt,) = drill_attempts(Exercise(), timelines)
    assert attempt == Attempt(
        "pkg/a.py", "ann", "2026-W50-a1b2", True, NOW, 39, "Round prices half up"
    )
    Exercise.type = ExerciseType.INJECTED_BUG
    assert drill_attempts(Exercise(), timelines) == ()


def test_the_settings_carry_the_declared_areas_and_the_dismissed_suggestions():
    config = parse_config(
        "version: 1\npython: '3.12'\ninstall: pip install -e .\nsources: [src]\n"
        "ai: {provider: anthropic, model: m, price_eur_per_mtok: {input: 3, output: 15}}\n"
        "critical_paths: ['src/desk/routing/**']\nnot_critical: ['src/desk/reporting/**']\n"
        "areas: [{name: Risk checks, paths: ['src/desk/risk/**', 'src/desk/limits.py']}]\n"
    )
    settings = ReportSettings.from_config(config)
    assert settings.areas == (
        DeclaredArea("Risk checks", ("src/desk/risk/**", "src/desk/limits.py")),
    )
    assert (settings.critical_paths, settings.not_critical) == (
        ("src/desk/routing/**",),
        ("src/desk/reporting/**",),
    )
    assert (ReportSettings().areas, ReportSettings().not_critical) == ((), ())
