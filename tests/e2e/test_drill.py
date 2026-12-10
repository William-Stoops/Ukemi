"""``ukemi try --drill``, then ``ukemi drill``: participants judged later on the kept exercise."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from tests.conftest import FIXTURES, git, make_repo
from ukemi.cli import DRILL_SECRETS, app

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.git, pytest.mark.slow]


def invoke(*args):
    return CliRunner().invoke(app, [str(arg) for arg in args])


@dataclass(frozen=True)
class Drill:
    repo: Path
    out: Path
    output: str

    @property
    def saved(self):
        return json.loads((self.out / DRILL_SECRETS).read_text())

    def branch(self, login):
        return f"answer/{self.saved['exercise_id']}/{login}"

    def fix(self, clone, patch):
        """Undo the injected bug in ``clone`` and write the patch a participant would send."""
        module = json.loads((clone / ".ukemi" / "exercise.json").read_text())["module"]
        shutil.copy(self.repo / module, clone / module)
        branch = git(clone, "branch", "--show-current").strip()
        patch.write_text(git(clone, "diff", f"origin/{branch}"))
        return patch

    def leaks(self, *texts):
        secrets = (self.saved["identity"], self.saved["salt"])
        results = (self.out / "forge" / "results.jsonl").read_text()
        return [secret for secret in secrets for text in (*texts, results) if secret in text]


@pytest.fixture(scope="module")
def drill(tmp_path_factory):
    """One exercise kept by ``ukemi try --drill``, shared by the tests below (generation is slow)."""
    root = tmp_path_factory.mktemp("drill")
    repo = make_repo(FIXTURES / "shop", root / "shop")
    out = root / "out"
    result = invoke("try", repo, "--out", out, "--week", "2026-W51", "--unsafe", "--drill")
    assert result.exit_code == 0, result.output
    return Drill(repo, out, result.output)


def test_try_drill_keeps_the_seal_key_owner_only(drill):
    assert f"ukemi drill start {drill.out} --login <login>" in drill.output
    assert (drill.out / DRILL_SECRETS).stat().st_mode & 0o777 == 0o600
    assert not drill.leaks(drill.output)


def test_a_participant_on_the_forge_is_started_judged_and_timed(drill, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    out, branch = drill.out, drill.branch("alice")
    empty = tmp_path / "empty.patch"
    empty.write_text("")
    result = invoke("drill", "submit", out, "--login", "alice", "--patch", empty)
    assert result.exit_code == 2
    assert "has not started" in result.output
    result = invoke("drill", "start", out, "--login", "alice")
    assert result.exit_code == 0, result.output
    assert "git clone --single-branch --branch" in result.output

    solve = tmp_path / "solve"
    forge = str(out / "forge" / "exercises.git")
    git(tmp_path, "clone", "--quiet", "--single-branch", "--branch", branch, forge, "solve")
    assert "ukemi drill submit" in (solve / "EXERCISE.md").read_text()
    (solve / "src/shop/notes.py").write_text("NOTE = 1\n")
    git(solve, "add", "src/shop/notes.py")
    wrong = tmp_path / "wrong.patch"
    wrong.write_text(git(solve, "diff", f"origin/{branch}"))
    git(solve, "rm", "--quiet", "--force", "src/shop/notes.py")
    fix = drill.fix(solve, tmp_path / "fix.patch")

    result = invoke("drill", "submit", out, "--login", "alice", "--patch", wrong, "--unsafe")
    assert result.exit_code == 0, result.output
    assert "attempt 1 of" in result.output
    assert ": failed" in result.output
    submit = ("drill", "submit", out, "--login", "alice", "--patch", fix, "--unsafe")
    result = invoke("--json", *submit)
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
    assert not drill.leaks(result.output, caplog.text)


def test_a_participant_from_a_bundle_hands_in_one_file_judged_as_it_is(drill, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    out, branch = drill.out, drill.branch("carol")
    sent = tmp_path / "sent"
    sent.mkdir()
    result = invoke("drill", "start", out, "--login", "carol", "--bundle", sent / "carol.bundle")
    assert result.exit_code == 0, result.output
    assert "send them carol.bundle, carol.md, carol-rendu.sh, nothing else" in result.output
    heads = git(tmp_path, "bundle", "list-heads", str(sent / "carol.bundle")).split()
    assert heads[1::2] == [f"refs/heads/{branch}"]

    home = tmp_path / "carol"  # carol's machine: the three files, then her clone
    shutil.copytree(sent, home)
    git(home, "clone", "--quiet", "--branch", branch, "carol.bundle", "solve")
    drill.fix(home / "solve", tmp_path / "unused.patch")
    done = subprocess.run(
        ["sh", "carol-rendu.sh", "solve"], cwd=home, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    answer = home / "carol-reponse.zip"

    result = invoke("drill", "submit", out, "--answer", answer, "--login", "carol")
    assert result.exit_code == 2
    assert "give it alone" in result.output
    result = invoke("drill", "submit", out, "--answer", answer, "--unsafe")
    assert result.exit_code == 0, result.output
    assert "attempt 1 of" in result.output

    result = invoke("drill", "status", out)
    assert "carol: bundle made" in result.output
    assert "declared opened" in result.output
    result = invoke("--json", "drill", "status", out)
    timelines = {timeline["login"]: timeline for timeline in json.loads(result.stdout)}
    assert timelines["carol"]["remote"] is True
    (judgment,) = timelines["carol"]["judgments"]
    assert (judgment["outcome"], judgment["within_slot"]) == ("passed", True)
    assert not drill.leaks(result.output, caplog.text)
