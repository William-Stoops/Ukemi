"""Local drills on a real local forge and real git, with the judge's scripted sandbox."""

from __future__ import annotations

import filecmp
import re
import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from tests.conftest import git
from tests.fakes import ScriptedScanner
from tests.integration.test_judge import CANARY, CONFIG, HIDDEN, VISIBLE, Clock, ScriptedSandbox
from ukemi.adapters.age_crypto import AgeCrypto
from ukemi.adapters.git_cli import GitCli
from ukemi.adapters.jsonl_store import JsonlStore
from ukemi.adapters.local_forge import LocalForge
from ukemi.application.drill import ParticipantClock, RunDrill
from ukemi.application.drill_answer import read_answer
from ukemi.application.generate import ExerciseBundle
from ukemi.application.judge import EvaluateSubmission
from ukemi.application.publish import DRILL_SLOT_MINUTES, ExercisePage, PublishExercise
from ukemi.application.record import RecordResult
from ukemi.application.start import StartAttempt
from ukemi.domain.errors import ConfigError, SecurityViolationError
from ukemi.domain.models import (
    Difficulty,
    ExerciseSpec,
    ExerciseType,
    HiddenSuite,
    ReferenceChange,
    VerdictOutcome,
    VerdictReason,
)

pytestmark = pytest.mark.git
EXERCISE = "2026-W51-a1b2"
SALT = bytes(range(32))
FIX = "--- a/src/pkg/mod.py\n+++ b/src/pkg/mod.py\n@@ -1,2 +1,2 @@\n def f():\n-    return 1\n+    return 2\n"
WRONG = "--- a/src/pkg/mod.py\n+++ b/src/pkg/mod.py\n@@ -1,2 +1,2 @@\n def f():\n-    return 1\n+    return 3\n"


@pytest.fixture
def drill(tmp_path):
    """An exercise published in a local forge, nobody started yet."""
    return make_drill(tmp_path)


def make_drill(tmp_path, config=CONFIG, page=ExercisePage.DRILL):
    """Publish the exercise with ``config`` and ``page``; the use case, its keys and its clock."""
    clock, crypto = Clock(), AgeCrypto()
    keys = crypto.generate()
    forge = LocalForge(tmp_path / "forge", clock)
    tree = tmp_path / "exercise"
    (tree / "src/pkg").mkdir(parents=True)
    (tree / "tests").mkdir()
    (tree / "src/pkg/__init__.py").write_text("")
    (tree / ".gitignore").write_text(".venv\n__pycache__/\n")  # as most projects have
    (tree / "src/pkg/mod.py").write_text("def f():\n    return 1\n")
    (tree / "tests/test_mod.py").write_text("def test_visible():\n    assert True\n")
    hidden = f"def test_h1():\n    assert '{CANARY}'\n\ndef test_h2():\n    assert True\n"
    bundle = ExerciseBundle(
        spec=ExerciseSpec(
            id=EXERCISE, type=ExerciseType.CHANGE_REQUEST, module="src/pkg/mod.py",
            title="f returns 2", ticket="f should return 2", difficulty=Difficulty.MEDIUM,
            target_minutes=30, max_attempts=2,
        ),
        tree=tree,
        hidden=HiddenSuite((("tests/test_hidden.py", hidden),), HIDDEN, HIDDEN, (VISIBLE,)),
        reference=ReferenceChange(FIX, ("src/pkg/mod.py",), 2),
        debrief="debrief",
        seed="local/x:2026-W51:0",
        flaky=frozenset(),
    )  # fmt: skip
    publish = PublishExercise(forge, crypto, clock, ScriptedScanner(), page)
    publish.execute(bundle, config, keys.public)
    vcs, work = GitCli(), tmp_path / "work"
    work.mkdir()
    store = JsonlStore(tmp_path / "forge" / "results.jsonl")
    evaluate = EvaluateSubmission(forge, vcs, ScriptedSandbox(), crypto, clock, work)
    journal = JsonlStore(tmp_path / "forge" / "drill.jsonl")
    record = RecordResult(forge, store)
    use_case = RunDrill(
        forge, vcs, StartAttempt(forge), evaluate, record, store, journal, clock, work
    )
    return use_case, keys, clock


def test_a_participant_opens_then_is_judged_without_generating_again(drill):
    use_case, keys, clock = drill
    start = use_case.start(EXERCISE, "ada")
    assert start.branch == f"answer/{EXERCISE}/ada"
    clock.value += timedelta(minutes=37)
    record = use_case.submit(EXERCISE, "ada", FIX, keys.secret, SALT).record
    assert (record.outcome, record.attempt, record.duration_min) == (VerdictOutcome.PASSED, 1, 37)
    assert (record.hidden_passed, record.hidden_total) == (2, 2)


def test_attempts_are_counted_per_participant_and_capped(drill):
    use_case, keys, _ = drill
    use_case.start(EXERCISE, "ada")
    use_case.start(EXERCISE, "bob")
    first = use_case.submit(EXERCISE, "ada", WRONG, keys.secret, SALT).record
    second = use_case.submit(EXERCISE, "ada", FIX, keys.secret, SALT).record
    third = use_case.submit(EXERCISE, "ada", FIX, keys.secret, SALT).record
    assert [r.outcome for r in (first, second)] == [VerdictOutcome.FAILED, VerdictOutcome.PASSED]
    assert (third.outcome, third.reason) == (
        VerdictOutcome.NOT_JUDGED,
        VerdictReason.NO_ATTEMPTS_LEFT,
    )
    bob = use_case.submit(EXERCISE, "bob", FIX, keys.secret, SALT).record
    assert (bob.attempt, bob.outcome) == (1, VerdictOutcome.PASSED)


def test_a_submission_needs_a_start_and_a_patch_that_applies(drill):
    use_case, keys, _ = drill
    with pytest.raises(ConfigError, match="has not started"):
        use_case.submit(EXERCISE, "ada", FIX, keys.secret, SALT)
    use_case.start(EXERCISE, "ada")
    with pytest.raises(ConfigError, match="does not apply"):
        use_case.submit(EXERCISE, "ada", FIX.replace("return 1", "return 9"), keys.secret, SALT)
    assert use_case.submit(EXERCISE, "ada", FIX, keys.secret, SALT).record.attempt == 1


def test_another_key_cannot_open_the_seal(drill):
    use_case, _, _ = drill
    use_case.start(EXERCISE, "ada")
    with pytest.raises(SecurityViolationError):
        use_case.submit(EXERCISE, "ada", FIX, AgeCrypto().generate().secret, SALT)


def test_an_unknown_exercise_is_refused(drill):
    use_case, _, _ = drill
    with pytest.raises(ConfigError, match="no exercise"):
        use_case.start("2026-W51-ffff", "ada")


def test_the_exercise_page_explains_the_local_drill_without_assistant(drill, tmp_path):
    use_case, _, _ = drill
    branch = use_case.exercise(EXERCISE).branch
    repository = tmp_path / "forge" / "exercises.git"
    raw = GitCli().read_file(repository, branch, "EXERCISE.md")
    assert raw is not None
    page = raw.decode()
    assert f"{DRILL_SLOT_MINUTES} minutes from your start" in page
    assert "Switch off every AI assistant" in page
    assert "f should return 2" in page  # the ticket
    assert f"git diff origin/answer/{EXERCISE}/<your-login> > fix.patch" in page
    assert "sh <your-login>-submit.sh solve" in page  # from a bundle
    assert "ukemi drill submit <drill> --login <your-login> --patch fix.patch" in page
    assert "/start" not in page
    assert "pull request" not in page
    assert CANARY not in page


def test_timelines_give_each_opening_and_judgment_from_trusted_times(drill):
    use_case, keys, clock = drill
    opened = clock.value
    use_case.start(EXERCISE, "operator")
    use_case.start(EXERCISE, "ada")
    clock.value += timedelta(minutes=3)
    use_case.start(EXERCISE, "bob")
    clock.value = opened + timedelta(minutes=44, seconds=59)
    use_case.submit(EXERCISE, "ada", WRONG, keys.secret, SALT)
    clock.value = opened + timedelta(minutes=45, seconds=1)
    use_case.submit(EXERCISE, "ada", FIX, keys.secret, SALT)
    ada, bob = use_case.timelines(EXERCISE, SALT, exclude={"operator"})
    assert (ada.login, ada.opened_at, bob.login, bob.judgments) == ("ada", opened, "bob", ())
    assert [(j.record.attempt, j.record.outcome, j.within_slot) for j in ada.judgments] == [
        (1, VerdictOutcome.FAILED, True),
        (2, VerdictOutcome.PASSED, False),
    ]
    assert ada.judgments[1].elapsed == timedelta(minutes=45, seconds=1)
    assert bob.opened_at == opened + timedelta(minutes=3)
    other_salt = bytes(32)
    assert all(not t.judgments for t in use_case.timelines(EXERCISE, other_salt))


def clone(source, dest, branch, *extra):
    git(dest.parent, "clone", "--quiet", *extra, "--branch", branch, str(source), dest.name)
    return dest


def same_files(left, right):
    """True when both trees hold the same files with the same bytes, ``.git`` aside."""
    compared = filecmp.dircmp(left, right, ignore=[".git"])
    pending = [compared]
    while pending:
        current = pending.pop()
        _, mismatch, errors = filecmp.cmpfiles(
            current.left, current.right, current.common_files, shallow=False
        )
        if current.left_only or current.right_only or mismatch or errors:
            return False
        pending.extend(current.subdirs.values())
    return True


def test_a_bundle_holds_the_participant_branch_and_nothing_else(drill, tmp_path):
    use_case, keys, _ = drill
    use_case.start(EXERCISE, "operator")
    use_case.start(EXERCISE, "ada")
    use_case.submit(EXERCISE, "ada", WRONG, keys.secret, SALT)
    issued = use_case.bundle(EXERCISE, "carol", tmp_path / "carol.bundle")
    heads = git(tmp_path, "bundle", "list-heads", str(issued.path)).splitlines()
    branch = f"answer/{EXERCISE}/carol"
    assert [line.split()[1] for line in heads] == [f"refs/heads/{branch}"]
    assert heads[0].split()[0] == issued.start.start.sha

    from_bundle = clone(issued.path, tmp_path / "from-bundle", branch)
    forge = tmp_path / "forge" / "exercises.git"
    local = clone(forge, tmp_path / "local", branch, "--single-branch")
    assert git(from_bundle, "rev-parse", "HEAD") == git(local, "rev-parse", "HEAD")
    refs = ("for-each-ref", "--format=%(refname) %(objectname)")
    assert git(from_bundle, *refs) == git(local, *refs)
    assert same_files(from_bundle, local)
    assert git(from_bundle, "log", "--format=%s").splitlines() == [
        f"ukemi: start {EXERCISE} carol",
        f"ukemi: exercise {EXERCISE}",
    ]


def test_the_bundle_comes_with_instructions_that_hold_no_ticket(drill, tmp_path):
    use_case, _, _ = drill
    issued = use_case.bundle(EXERCISE, "carol", tmp_path / "carol.bundle")
    assert issued.instructions == tmp_path / "carol.md"
    text = issued.instructions.read_text()
    assert "Clone it only when you are ready" in text
    assert f"git clone --branch answer/{EXERCISE}/carol carol.bundle solve" in text
    assert "f should return 2" not in text
    with pytest.raises(ConfigError, match=r"\.bundle"):
        use_case.bundle(EXERCISE, "carol", tmp_path / "carol.zip")


def test_from_a_bundle_the_exercise_time_is_the_one_the_participant_declared(drill, tmp_path):
    use_case, keys, clock = drill
    made = clock.value
    use_case.bundle(EXERCISE, "carol", tmp_path / "carol.bundle")
    clock.value = made + timedelta(days=1)  # the patch arrives the next day
    times = ParticipantClock(made + timedelta(hours=2), made + timedelta(hours=2, minutes=39))
    with pytest.raises(ConfigError, match="works from a bundle"):
        use_case.submit(EXERCISE, "carol", FIX, keys.secret, SALT)
    for wrong in (
        ParticipantClock(times.submitted_at, times.opened_at),
        ParticipantClock(made - timedelta(minutes=11), times.submitted_at),
        ParticipantClock(times.opened_at, clock.value + timedelta(minutes=11)),
    ):
        with pytest.raises(ConfigError, match="declared"):
            use_case.submit(EXERCISE, "carol", FIX, keys.secret, SALT, wrong)
    record = use_case.submit(EXERCISE, "carol", FIX, keys.secret, SALT, times).record
    assert (record.attempt, record.outcome) == (1, VerdictOutcome.PASSED)  # nothing consumed

    use_case.start(EXERCISE, "ada")
    with pytest.raises(ConfigError, match="works on the forge"):
        use_case.submit(EXERCISE, "ada", FIX, keys.secret, SALT, times)

    ada, carol = use_case.timelines(EXERCISE, SALT)
    assert (ada.remote, carol.remote) == (False, True)
    (judgment,) = carol.judgments
    assert judgment.declared == times
    assert judgment.elapsed == timedelta(days=1)  # start to judge: not the exercise
    assert judgment.exercise_time == timedelta(minutes=39)
    assert judgment.within_slot is True


def hand_in(script, folder):
    """What a participant does: run the script sent with the bundle, with sh alone."""
    return subprocess.run(
        ["sh", script.name, "solve"], cwd=folder, capture_output=True, text=True, check=False
    )


def test_the_script_hands_in_the_sources_and_both_times_in_one_zip(drill, tmp_path):
    use_case, keys, clock = drill
    clock.value = datetime.now(UTC)  # the script reads real clocks: git's reflog and date
    issued = use_case.bundle(EXERCISE, "carol", tmp_path / "carol.bundle")
    assert issued.script == tmp_path / "carol-submit.sh"
    assert "sh carol-submit.sh solve" in issued.instructions.read_text()
    solve = clone(issued.path, tmp_path / "solve", f"answer/{EXERCISE}/carol")
    nothing = hand_in(issued.script, tmp_path)
    assert (nothing.returncode, "nothing to hand in") == (1, nothing.stderr.split(":")[0])

    (solve / "src/pkg/mod.py").write_text("def f():\n    return 2\n")
    (solve / "src/pkg/__pycache__").mkdir()
    (solve / "src/pkg/__pycache__/mod.cpython-312.pyc").write_bytes(b"\x00cache")
    (solve / "tests/test_mod.py").write_text("def test_visible():\n    assert 1\n")
    done = hand_in(issued.script, tmp_path)
    assert done.returncode == 0, done.stderr
    assert "tests/test_mod.py" in done.stderr  # left out, and the participant is told

    answer = read_answer((tmp_path / "carol-answer.zip").read_bytes())
    assert (answer.exercise_id, answer.login) == (EXERCISE, "carol")
    assert "+++ b/src/pkg/mod.py" in answer.patch
    assert "__pycache__" not in answer.patch
    assert "tests/" not in answer.patch
    reflog = git(solve, "reflog", "--date=iso-strict").splitlines()[-1]
    cloned = re.search(r"@\{([^}]+)\}: clone: from", reflog)  # git writes UTC as Z or +00:00
    assert cloned is not None
    assert answer.opened_at == datetime.fromisoformat(cloned.group(1))
    assert answer.opened_at <= answer.submitted_at <= datetime.now(UTC)

    assert use_case.judged_answers(EXERCISE) == frozenset()
    record = use_case.submit_answer(EXERCISE, answer, keys.secret, SALT, "ab" * 32).record
    assert (record.attempt, record.outcome) == (1, VerdictOutcome.PASSED)
    assert use_case.judged_answers(EXERCISE) == {"ab" * 32}
    (carol,) = use_case.timelines(EXERCISE, SALT)
    assert carol.judgments[0].declared == ParticipantClock(answer.opened_at, answer.submitted_at)
    with pytest.raises(ConfigError, match="not 2026-W51-ffff"):
        use_case.submit_answer("2026-W51-ffff", answer, keys.secret, SALT)
