"""``ukemi drill``: one exercise generated once, participants judged later on it."""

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
    def hidden(self):
        return self.out / ".ukemi"

    @property
    def saved(self):
        return json.loads((self.hidden / DRILL_SECRETS).read_text())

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
        results = (self.hidden / "forge" / "results.jsonl").read_text()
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


def test_drill_new_shows_only_what_to_send_and_what_came_back(drill):
    assert sorted(path.name for path in drill.out.iterdir()) == [".ukemi", "received", "send"]
    sent = {path.name for path in (drill.out / "send").iterdir()}  # drill send may add one
    assert {"exercise-carol.sh", "exercise-dave.sh"} <= sent
    assert all(name.startswith("exercise-") and name.endswith(".sh") for name in sent)
    for login in ("carol", "dave"):
        assert f"──── to send to {login}, with {drill.out}/send/exercise-{login}.sh" in (
            drill.output
        )
        assert f"    sh exercise-{login}.sh\n" in drill.output
    assert f"ukemi drill judge {drill.out}" in drill.output
    assert (drill.hidden / DRILL_SECRETS).stat().st_mode & 0o777 == 0o600
    assert not drill.leaks(drill.output)
    again = invoke("drill", "new", drill.repo, "--for", "erin", "--out", drill.out)
    assert again.exit_code == 2
    assert "already holds a drill" in again.output


def test_drill_send_makes_a_file_when_it_is_sent_and_only_once(drill):
    result = invoke("drill", "send", drill.out, "--for", "erin")
    assert result.exit_code == 0, result.output
    assert (drill.out / "send" / "exercise-erin.sh").is_file()
    assert "Here is your Ukemi exercise, attached." in result.output
    again = invoke("drill", "send", drill.out, "--for", "erin")
    assert again.exit_code == 2
    assert "send that file" in again.output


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
    forge = str(drill.hidden / "forge" / "exercises.git")
    git(tmp_path, "clone", "--quiet", "--single-branch", "--branch", branch, forge, "solve")
    assert "## The ticket" in (solve / "EXERCISE.md").read_text()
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
        ["sh", f"{login}-submit.sh", "solve"], cwd=home, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    return home / f"{login}-answer.zip"


def test_the_former_bundle_journey_still_works(drill, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    out, sent = drill.out, tmp_path / "sent" / "gail"
    sent.mkdir(parents=True)
    result = invoke("drill", "start", out, "--login", "gail", "--bundle", sent / "gail.bundle")
    assert result.exit_code == 0, result.output
    assert "send them gail.bundle, gail.md, gail-submit.sh, nothing else" in result.output
    heads = git(tmp_path, "bundle", "list-heads", str(sent / "gail.bundle")).split()
    assert heads[1::2] == [f"refs/heads/{drill.branch('gail')}"]
    answer = hand_in(drill, sent, tmp_path / "gail")

    result = invoke("drill", "submit", out, "--answer", answer, "--login", "gail")
    assert result.exit_code == 2
    assert "give it alone" in result.output
    result = invoke("drill", "submit", out, "--answer", answer, "--unsafe")
    assert result.exit_code == 0, result.output
    assert "Your attempt 1 of 2: passed." in result.output
    result = invoke("--json", "drill", "status", out)
    timelines = {timeline["login"]: timeline for timeline in json.loads(result.stdout)}
    (judgment,) = timelines["gail"]["judgments"]
    assert (judgment["outcome"], judgment["within_slot"]) == ("passed", True)
    assert not drill.leaks(result.output, caplog.text)


def participant(drill, login, home, *args, answers=""):
    """What a participant does on their machine: the file received, then sh, nothing else."""
    if not home.exists():
        home.mkdir()
        shutil.copy(drill.out / "send" / f"exercise-{login}.sh", home)
    done = subprocess.run(
        ["sh", f"exercise-{login}.sh", *args],
        cwd=home,
        input=answers,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def fix(drill, home):
    module = json.loads((home / "exercise/.ukemi/exercise.json").read_text())["module"]
    shutil.copy(drill.repo / module, home / "exercise" / module)


def test_the_participants_files_go_from_send_to_received_and_back(drill, tmp_path):
    out, received = drill.out, drill.out / "received"
    carol, dave = tmp_path / "carol", tmp_path / "dave"
    assert "Go: the clock started" in participant(drill, "carol", carol, answers="y\n")
    fix(drill, carol)
    participant(drill, "carol", carol, "submit", answers="n\n")
    shutil.copy(carol / "carol-answer.zip", received / "carol-1.zip")
    participant(drill, "dave", dave, answers="y\n")
    (dave / "exercise/src/shop/notes.py").write_text("NOTE = 1\n")  # misses the bug
    participant(drill, "dave", dave, "submit", answers="n\n")
    shutil.copy(dave / "dave-answer.zip", received / "dave-1.zip")
    (received / "junk.zip").write_bytes(b"not a zip")

    result = invoke("drill", "judge", out, "--unsafe")
    assert result.exit_code == 2, result.output  # the junk is refused, the rest judged
    assert "junk.zip: refused, the answer is not a zip file" in result.output
    assert "──── to send to carol (carol-1.zip) ────\nYour attempt 1 of 2: passed." in (
        result.output
    )
    assert 'run "sh exercise-carol.sh submit" again without changing anything' in result.output
    assert "──── to send to dave (dave-1.zip) ────\nYour attempt 1 of 2: failed." in result.output
    assert "You have 1 attempt left:" in result.output

    participant(drill, "carol", carol, "submit", answers="30\n5\ny\nn\n\n")
    shutil.copy(carol / "carol-answer.zip", received / "carol-2.zip")
    fix(drill, dave)
    last = participant(drill, "dave", dave, "submit", answers="40\n3\ny\nn\nfine\n")
    assert "This is attempt 2 of 2, the last one." in last
    shutil.copy(dave / "dave-answer.zip", received / "dave-2.zip")
    (received / "junk.zip").unlink()
    result = invoke("drill", "judge", out, "--unsafe")
    assert result.exit_code == 0, result.output
    assert "your verdict stays" in result.output  # carol's survey, not judged again
    assert "Your attempt 2 of 2: passed." in result.output  # dave's last attempt
    assert "carol has finished: send their second exercise (rule 2)" in result.output
    assert "2 handled now, 2 before, 0 refused" in result.output

    status = invoke("drill", "status", out).output
    assert "survey back, finished: 30 min felt, clarity 5/5" in status
    assert 'assistant: no, "fine"' in status


def test_two_drills_of_one_draw_have_two_ids_and_keep_their_answers(drill, tmp_path):
    # Rule 2 generates the second exercise in advance: same repository, week and draw.
    second = tmp_path / "second"
    new = ("drill", "new", drill.repo, "--for", "carol", "--type", "injected_bug", "--out", second)
    result = invoke(*new, "--week", "2026-W51", "--unsafe")
    assert result.exit_code == 0, result.output
    other = Drill(drill.repo, second, result.output)
    assert other.saved["exercise_id"] != drill.saved["exercise_id"]

    home = tmp_path / "carol"
    participant(drill, "carol", home, answers="y\n")
    fix(drill, home)
    participant(drill, "carol", home, "submit", answers="n\n")
    shutil.copy(home / "carol-answer.zip", second / "received" / "carol-1.zip")
    result = invoke("drill", "judge", second, "--unsafe")
    assert result.exit_code == 2, result.output
    first, then = drill.saved["exercise_id"], other.saved["exercise_id"]
    assert f"carol-1.zip: refused, this answer is for exercise {first}, not {then}" in (
        result.output
    )
    results = (other.hidden / "forge" / "results.jsonl").read_text().splitlines()
    assert len(results) == 1  # the self-test of its reference change, nothing else
