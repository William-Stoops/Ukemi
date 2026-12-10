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
    """One drill made by ``ukemi drill new``, shared by the tests below (generation is slow)."""
    root = tmp_path_factory.mktemp("drill")
    repo = make_repo(FIXTURES / "shop", root / "shop")
    out = root / "out"
    new = ("drill", "new", repo, "--for", "carol,dave", "--type", "injected_bug", "--out", out)
    result = invoke(*new, "--week", "2026-W51", "--unsafe")
    assert result.exit_code == 0, result.output
    return Drill(repo, out, result.output)


def test_drill_new_bundles_the_exercise_for_each_participant(drill):
    for login in ("carol", "dave"):
        folder = drill.out / "send" / login
        assert f"  {login}: {folder} ({login}.bundle, {login}.md, {login}-rendu.sh)" in drill.output
        assert sorted(path.name for path in folder.iterdir()) == [
            f"{login}-rendu.sh",
            f"{login}.bundle",
            f"{login}.md",
        ]
    assert (drill.out / "inbox").is_dir()
    assert f"ukemi drill judge {drill.out}" in drill.output
    assert (drill.out / DRILL_SECRETS).stat().st_mode & 0o777 == 0o600
    assert not drill.leaks(drill.output)
    again = invoke("drill", "new", drill.repo, "--for", "erin", "--out", drill.out)
    assert again.exit_code == 2
    assert "already holds a drill" in again.output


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


def hand_in(drill, sent, home, *, fix=True):
    """A participant's machine: the files received, the clone, the work, then the script."""
    login = sent.name
    shutil.copytree(sent, home)
    git(home, "clone", "--quiet", "--branch", drill.branch(login), f"{login}.bundle", "solve")
    if fix:
        drill.fix(home / "solve", home / "unused.patch")
    else:  # a change that misses the bug
        (home / "solve/src/shop/notes.py").write_text("NOTE = 1\n")
    done = subprocess.run(
        ["sh", f"{login}-rendu.sh", "solve"], cwd=home, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    return home / f"{login}-reponse.zip"


def test_a_participant_from_a_bundle_hands_in_one_file_judged_as_it_is(drill, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    out = drill.out
    heads = git(tmp_path, "bundle", "list-heads", str(out / "send/carol/carol.bundle")).split()
    assert heads[1::2] == [f"refs/heads/{drill.branch('carol')}"]
    answer = hand_in(drill, out / "send" / "carol", tmp_path / "carol")

    result = invoke("drill", "submit", out, "--answer", answer, "--login", "carol")
    assert result.exit_code == 2
    assert "give it alone" in result.output
    result = invoke("drill", "submit", out, "--answer", answer, "--unsafe")
    assert result.exit_code == 0, result.output
    assert "carol, attempt 1 of 2, 0 min" in result.output
    assert "by their clock: passed" in result.output

    result = invoke("drill", "status", out)
    assert "carol: bundle made" in result.output
    assert "declared opened" in result.output
    result = invoke("--json", "drill", "status", out)
    timelines = {timeline["login"]: timeline for timeline in json.loads(result.stdout)}
    assert timelines["carol"]["remote"] is True
    (judgment,) = timelines["carol"]["judgments"]
    assert (judgment["outcome"], judgment["within_slot"]) == ("passed", True)
    assert not drill.leaks(result.output, caplog.text)


def test_drill_judge_judges_each_answer_in_the_inbox_once(drill, tmp_path):
    out, inbox = drill.out, drill.out / "inbox"
    missed = hand_in(drill, out / "send" / "dave", tmp_path / "first", fix=False)
    shutil.copy(missed, inbox / "dave-1.zip")  # handed in within a second: the name decides
    fixed = hand_in(drill, out / "send" / "dave", tmp_path / "second")
    shutil.copy(fixed, inbox / "dave-2.zip")
    (inbox / "junk.zip").write_bytes(b"not a zip")

    result = invoke("drill", "judge", out, "--unsafe")
    assert result.exit_code == 2, result.output  # the junk is refused, the rest judged
    assert "junk.zip: refused, the answer is not a zip file" in result.output
    lines = [line for line in result.output.splitlines() if line.startswith("dave-")]
    assert lines[0].startswith("dave-1.zip: dave, attempt 1 of 2")  # handed in first
    assert ": failed" in lines[0]
    assert lines[1].startswith("dave-2.zip: dave, attempt 2 of 2")
    assert ": passed" in lines[1]
    assert "2 judged now, 0 before, 1 refused" in result.output

    (inbox / "junk.zip").unlink()
    result = invoke("drill", "judge", out, "--unsafe")
    assert result.exit_code == 0, result.output
    assert "0 judged now, 2 before, 0 refused" in result.output
