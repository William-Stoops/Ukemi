"""The judge on a real local forge and real git, with a scripted sandbox."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from tests.fakes import ScriptedScanner
from ukemi.adapters.age_crypto import AgeCrypto
from ukemi.adapters.git_cli import GitCli
from ukemi.adapters.jsonl_store import JsonlStore
from ukemi.adapters.local_forge import LocalForge
from ukemi.application.generate import ExerciseBundle
from ukemi.application.judge import EvaluateRequest, EvaluateSubmission
from ukemi.application.publish import PublishExercise
from ukemi.application.record import RecordResult
from ukemi.application.start import StartAttempt
from ukemi.config import parse_config
from ukemi.domain.errors import ForgeError, SandboxError, SecurityViolationError
from ukemi.domain.models import (
    Difficulty,
    ExerciseSpec,
    ExerciseType,
    HiddenSuite,
    ReferenceChange,
    TestOutcome,
    TestRunResult,
    VerdictOutcome,
    VerdictReason,
)
from ukemi.ports.sandbox import SandboxEnvironment

pytestmark = pytest.mark.git

CANARY = "CANARY_7f3a9c"
RECIPIENT = "age1jczdyyerzrcnwqrht3lwprgu9nj2h2q5ce27w7wy3yj75vwhmstq54v365"
CONFIG = parse_config(f"""
version: 1
python: "3.12"
install: pip install -e .
sources: [src]
exercises: {{types: [injected_bug], max_attempts: 2}}
exercise_repository: local/x
seal: {{public_key: "{RECIPIENT}"}}
ai: {{provider: anthropic, model: m, price_eur_per_mtok: {{input: 3, output: 15}}}}
""")
HIDDEN = ("tests/test_hidden.py::test_h1", "tests/test_hidden.py::test_h2")
VISIBLE = "tests/test_mod.py::test_visible"
SALT = bytes(range(32))


class Clock:
    def __init__(self):
        self.value = datetime(2026, 12, 14, 6, 0, tzinfo=UTC)

    def now(self):
        return self.value


class ScriptedSandbox:
    """Passes hidden tests when the module returns 2; breaks the visible test on BREAK."""

    def __init__(self, failures=0, flaky_first=False):
        self.failures = failures
        self.flaky_first = flaky_first
        self.runs: list[tuple[str, ...]] = []
        self.trees: list[set[str]] = []

    def prepare(self, tree, install):
        if self.failures:
            self.failures -= 1
            raise SandboxError("docker is down")
        return SandboxEnvironment(root=tree, image="scripted")

    def run_pytest(self, tree, env, args, timeout_s):
        self.runs.append(tuple(args))
        self.trees.append({p.relative_to(tree).as_posix() for p in tree.rglob("*") if p.is_file()})
        source = (tree / "src/pkg/mod.py").read_text()
        fixed = "return 2" in source
        outcomes = {VISIBLE: TestOutcome.FAILED if "BREAK" in source else TestOutcome.PASSED}
        for test_id in HIDDEN:
            outcomes[test_id] = TestOutcome.PASSED if fixed else TestOutcome.FAILED
        if self.flaky_first and len(self.runs) == 1:
            outcomes[HIDDEN[0]] = TestOutcome.FAILED
        return TestRunResult(tuple(sorted(outcomes.items())), 0.5)


_BUNDLES: list[ExerciseBundle] = []


def world_bundle() -> ExerciseBundle:
    return _BUNDLES[-1]


@pytest.fixture
def world(tmp_path):
    clock = Clock()
    crypto = AgeCrypto()
    keys = crypto.generate()
    forge = LocalForge(tmp_path / "forge", clock)
    tree = tmp_path / "exercise"
    (tree / "src/pkg").mkdir(parents=True)
    (tree / "tests").mkdir()
    (tree / "src/pkg/__init__.py").write_text("")
    (tree / "src/pkg/mod.py").write_text("def f():\n    return 1\n")
    (tree / "tests/test_mod.py").write_text("def test_visible():\n    assert True\n")
    hidden_source = f"def test_h1():\n    assert '{CANARY}'\n\ndef test_h2():\n    assert True\n"
    bundle = ExerciseBundle(
        spec=ExerciseSpec(
            id="2026-W51-a1b2", type=ExerciseType.INJECTED_BUG, module="src/pkg/mod.py",
            title="Broken f", ticket="f should return 2", difficulty=Difficulty.EASY,
            target_minutes=30, max_attempts=2,
        ),
        tree=tree,
        hidden=HiddenSuite((("tests/test_hidden.py", hidden_source),), HIDDEN, HIDDEN, (VISIBLE,)),
        reference=ReferenceChange("diff", ("src/pkg/mod.py",), 2),
        debrief="debrief",
        seed="local/x:2026-W51:0",
        flaky=frozenset(),
    )  # fmt: skip
    publication = PublishExercise(forge, crypto, clock, ScriptedScanner()).execute(
        bundle, CONFIG, keys.public
    )
    clock.value += timedelta(minutes=5)
    StartAttempt(forge).execute(publication.exercise, "ada", publication.issue_number, "url")
    clock.value += timedelta(minutes=37)
    _BUNDLES.append(bundle)
    return forge, crypto, keys, clock, publication, tmp_path


def submit(world, files, *, author="ada", draft=False):
    forge, *_, tmp_path = world
    branch = "answer/2026-W51-a1b2/ada"
    work = tmp_path / f"submission-{len(list(tmp_path.iterdir()))}"
    forge.export_branch(branch, work)
    for path, content in files.items():
        target = work / path
        if content is None:
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
    forge.commit_tree(branch, work, "push", author)
    return forge.open_pull_request(branch, "exercise/2026-W51-a1b2", author, draft=draft)


def evaluate(world, pull, sandbox=None, attempt=1, identity=None):
    forge, crypto, keys, clock, _, tmp_path = world
    sandbox = sandbox or ScriptedSandbox()
    use_case = EvaluateSubmission(forge, GitCli(), sandbox, crypto, clock, tmp_path)
    request = EvaluateRequest(
        pull=pull, attempt=attempt, identity=identity or keys.secret, salt=SALT
    )
    return use_case.execute(request), sandbox


def test_correct_fix_passes_with_duration(world):
    evaluation, sandbox = evaluate(
        world, submit(world, {"src/pkg/mod.py": "def f():\n    return 2\n"})
    )
    record = evaluation.record
    assert (record.outcome, record.hidden_passed, record.hidden_total, record.regressions) == (
        VerdictOutcome.PASSED, 2, 2, 0,
    )  # fmt: skip
    assert record.duration_min == 37
    assert record.participant.startswith("hmac:")
    assert "tests/test_hidden.py" in sandbox.trees[0]
    assert ".ukemi/seal.age" in sandbox.trees[0]


def test_untouched_submission_fails(world):
    evaluation, sandbox = evaluate(world, submit(world, {"src/pkg/other.py": "x = 1\n"}))
    assert evaluation.record.outcome is VerdictOutcome.FAILED
    assert len(sandbox.runs) == 2  # the failed hidden tests are re-run once


def test_regression_gives_partial(world):
    pull = submit(world, {"src/pkg/mod.py": "def f():\n    return 2  # BREAK\n"})
    evaluation, _ = evaluate(world, pull)
    assert (evaluation.record.outcome, evaluation.record.regressions) == (VerdictOutcome.PARTIAL, 1)


@pytest.mark.parametrize(
    "path",
    [
        "tests/conftest.py",
        "conftest.py",
        "pyproject.toml",
        "src/sitecustomize.py",
        "src/x.pth",
        "tests/test_hidden.py",
        ".ukemi/exercise.json",
        ".github/workflows/x.yml",
        "README.md",
    ],
)
def test_forbidden_files_are_not_judged(world, path):
    evaluation, sandbox = evaluate(world, submit(world, {path: "x = 1\n"}))
    assert evaluation.record.outcome is VerdictOutcome.NOT_JUDGED
    assert evaluation.record.reason is VerdictReason.FORBIDDEN_FILE
    assert path in evaluation.forbidden_paths
    assert sandbox.runs == []


def test_suspicious_code_is_not_judged(world):
    source = "import pytest\n\ndef f():\n    return 2\n"
    evaluation, sandbox = evaluate(world, submit(world, {"src/pkg/mod.py": source}))
    assert evaluation.record.reason is VerdictReason.SUSPICIOUS_CODE
    assert evaluation.suspicions == ("imports_test_framework",)
    assert sandbox.runs == []


def test_deleting_a_source_file_is_allowed(world):
    evaluation, sandbox = evaluate(world, submit(world, {"src/pkg/__init__.py": None}))
    assert evaluation.record.outcome is VerdictOutcome.FAILED
    assert "src/pkg/__init__.py" not in sandbox.trees[0]


def test_draft_archived_and_exhausted_attempts(world):
    draft = submit(world, {"src/pkg/mod.py": "def f():\n    return 2\n"}, draft=True)
    assert evaluate(world, draft)[0].record.reason is VerdictReason.DRAFT
    ready = submit(world, {"src/pkg/x.py": "y = 1\n"})
    assert evaluate(world, ready, attempt=3)[0].record.reason is VerdictReason.NO_ATTEMPTS_LEFT
    world[3].value += timedelta(days=10)
    assert evaluate(world, ready)[0].record.reason is VerdictReason.EXERCISE_ARCHIVED


def test_someone_elses_branch_is_refused(world):
    pull = submit(world, {"src/pkg/mod.py": "def f():\n    return 2\n"}, author="mallory")
    with pytest.raises(ForgeError, match="author"):
        evaluate(world, pull)


def test_infrastructure_errors_are_retried_once(world):
    pull = submit(world, {"src/pkg/mod.py": "def f():\n    return 2\n"})
    assert (
        evaluate(world, pull, ScriptedSandbox(failures=1))[0].record.outcome
        is VerdictOutcome.PASSED
    )
    down = evaluate(world, pull, ScriptedSandbox(failures=2))[0].record
    assert (down.outcome, down.reason) == (
        VerdictOutcome.NOT_JUDGED,
        VerdictReason.INFRASTRUCTURE_ERROR,
    )


def test_unstable_hidden_test_is_flagged(world):
    pull = submit(world, {"src/pkg/mod.py": "def f():\n    return 2\n"})
    record = evaluate(world, pull, ScriptedSandbox(flaky_first=True))[0].record
    assert record.outcome is VerdictOutcome.PASSED
    assert [flag.value for flag in record.flags] == ["unstable"]


def test_wrong_judge_key_is_a_security_violation(world):
    pull = submit(world, {"src/pkg/mod.py": "def f():\n    return 2\n"})
    with pytest.raises(SecurityViolationError):
        evaluate(world, pull, identity=AgeCrypto().generate().secret)


def test_record_comments_and_appends_without_leaking_hidden_tests(world):
    forge, *_, tmp_path = world
    pull = submit(world, {"src/pkg/mod.py": "def f():\n    return 2\n"})
    evaluation, _ = evaluate(world, pull)
    store = JsonlStore(tmp_path / "results.jsonl")
    RecordResult(forge, store).execute(evaluation.record.to_json(), pull.number, 2)
    assert len(store.read_all()) == 1
    comment = forge.comments(pull.number)[-1]
    assert "**Verdict: passed**" in comment
    assert "| 2 / 2 | 0 | 37 min | 1 |" in comment
    everything = (tmp_path / "forge" / "forge.json").read_text() + store.read_all()[0]
    assert CANARY not in everything
    assert "test_h1" not in everything


def test_record_rejects_tampered_verdicts(world):
    forge, *_, tmp_path = world
    pull = submit(world, {"src/pkg/mod.py": "def f():\n    return 2\n"})
    evaluation, _ = evaluate(world, pull)
    data = json.loads(evaluation.record.to_json())
    data["hidden_passed"] = 10**6
    with pytest.raises(ValidationError):
        RecordResult(forge, JsonlStore(tmp_path / "r.jsonl")).execute(
            json.dumps(data), pull.number, 2
        )
    data["hidden_passed"] = 1
    data["comment"] = "free text"
    with pytest.raises(ValidationError):
        RecordResult(forge, JsonlStore(tmp_path / "r.jsonl")).execute(
            json.dumps(data), pull.number, 2
        )


def test_publishing_twice_is_a_no_op(world):
    forge, crypto, keys, clock, publication, tmp_path = world
    state = (tmp_path / "forge" / "forge.json").read_text()
    again = PublishExercise(forge, crypto, clock, ScriptedScanner()).execute(
        world_bundle(), CONFIG, keys.public
    )
    assert again.already_published
    assert again.branch == publication.branch
    assert (tmp_path / "forge" / "forge.json").read_text() == state


def test_existing_test_fingerprints_are_verified(tmp_path):
    from ukemi.application.judge import _verify_fingerprints

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("x")
    with pytest.raises(SecurityViolationError, match="fingerprint"):
        _verify_fingerprints(tmp_path, {"tests/test_a.py": "sha256:00"})


def test_publication_with_a_secret_is_aborted_before_any_push(world, tmp_path):
    from ukemi.ports.scanner import SecretFinding

    clock = Clock()
    crypto = AgeCrypto()
    forge = LocalForge(tmp_path / "other-forge", clock)
    scanner = ScriptedScanner((SecretFinding("src/pkg/settings.py", 3, "github-pat"),))
    bundle = world_bundle()
    with pytest.raises(
        SecurityViolationError, match=r"1 secrets found in 1 files \(src/pkg/settings.py\)"
    ):
        PublishExercise(forge, crypto, clock, scanner).execute(
            bundle, CONFIG, crypto.generate().public
        )
    assert forge.branch("exercise/2026-W51-a1b2") is None
