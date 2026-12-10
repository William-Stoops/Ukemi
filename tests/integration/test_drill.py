"""Local drills on a real local forge and real git, with the judge's scripted sandbox."""

from __future__ import annotations

from datetime import timedelta

import pytest

from tests.fakes import ScriptedScanner
from tests.integration.test_judge import CANARY, CONFIG, HIDDEN, VISIBLE, Clock, ScriptedSandbox
from ukemi.adapters.age_crypto import AgeCrypto
from ukemi.adapters.git_cli import GitCli
from ukemi.adapters.jsonl_store import JsonlStore
from ukemi.adapters.local_forge import LocalForge
from ukemi.application.drill import RunDrill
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
    clock, crypto = Clock(), AgeCrypto()
    keys = crypto.generate()
    forge = LocalForge(tmp_path / "forge", clock)
    tree = tmp_path / "exercise"
    (tree / "src/pkg").mkdir(parents=True)
    (tree / "tests").mkdir()
    (tree / "src/pkg/__init__.py").write_text("")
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
    publish = PublishExercise(forge, crypto, clock, ScriptedScanner(), ExercisePage.DRILL)
    publish.execute(bundle, CONFIG, keys.public)
    vcs, work = GitCli(), tmp_path / "work"
    work.mkdir()
    store = JsonlStore(tmp_path / "forge" / "results.jsonl")
    evaluate = EvaluateSubmission(forge, vcs, ScriptedSandbox(), crypto, clock, work)
    use_case = RunDrill(
        forge, vcs, StartAttempt(forge), evaluate, RecordResult(forge, store), store, work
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
    assert f"git diff origin/{branch} > fix.patch" in page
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
