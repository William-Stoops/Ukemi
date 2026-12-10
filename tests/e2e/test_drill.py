"""``ukemi try --drill``, then ``ukemi drill``: participants judged later on the kept exercise."""

from __future__ import annotations

import json
import logging
import shutil

import pytest
from typer.testing import CliRunner

from tests.conftest import git
from ukemi.cli import DRILL_SECRETS, app

pytestmark = [pytest.mark.git, pytest.mark.slow]


def invoke(*args):
    return CliRunner().invoke(app, [str(arg) for arg in args])


def test_participants_start_and_are_judged_without_generating_again(shop_repo, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    out = tmp_path / "drill"
    result = invoke("try", shop_repo, "--out", out, "--week", "2026-W51", "--unsafe", "--drill")
    assert result.exit_code == 0, result.output
    assert f"ukemi drill start {out} --login <login>" in result.output
    kept = out / DRILL_SECRETS
    assert kept.stat().st_mode & 0o777 == 0o600
    saved = json.loads(kept.read_text())

    empty = tmp_path / "empty.patch"
    empty.write_text("")
    result = invoke("drill", "submit", out, "--login", "alice", "--patch", empty)
    assert result.exit_code == 2
    assert "has not started" in result.output
    result = invoke("drill", "start", out, "--login", "alice")
    assert result.exit_code == 0, result.output
    assert "opened" in result.output

    solve = tmp_path / "solve"
    branch = f"answer/{saved['exercise_id']}/alice"
    git(tmp_path, "clone", "--quiet", "--branch", branch, str(out / "forge/exercises.git"), "solve")
    exercise = json.loads((solve / ".ukemi" / "exercise.json").read_text())
    assert "ukemi drill submit" in (solve / "EXERCISE.md").read_text()
    wrong = tmp_path / "wrong.patch"
    (solve / "src/shop/notes.py").write_text("NOTE = 1\n")
    git(solve, "add", "src/shop/notes.py")
    wrong.write_text(git(solve, "diff", f"origin/{exercise['branch']}"))
    git(solve, "rm", "--quiet", "--force", "src/shop/notes.py")
    shutil.copy(shop_repo / exercise["module"], solve / exercise["module"])  # undo the bug
    fix = tmp_path / "fix.patch"
    fix.write_text(git(solve, "diff", f"origin/{exercise['branch']}"))

    result = invoke("drill", "submit", out, "--login", "alice", "--patch", wrong, "--unsafe")
    assert result.exit_code == 0, result.output
    assert "attempt 1 of" in result.output
    assert ": failed" in result.output
    result = invoke(
        "--json", "drill", "submit", out, "--login", "alice", "--patch", fix, "--unsafe"
    )
    assert result.exit_code == 0, result.output
    verdict = json.loads(result.stdout)
    assert (verdict["attempt"], verdict["outcome"]) == (2, "passed")
    result = invoke("drill", "status", out)
    assert result.exit_code == 0, result.output
    assert "alice: opened " in result.output
    assert "operator" not in result.output  # the self-test of try is not a participant
    assert "attempt 1: judged" in result.output
    assert "attempt 2: judged" in result.output
    assert ": passed, hidden tests" in result.output
    results = (out / "forge" / "results.jsonl").read_text()
    assert len(results.splitlines()) == 3  # the self-test of try, then alice twice
    assert saved["identity"] not in result.output + caplog.text + results
    assert saved["salt"] not in caplog.text + results
