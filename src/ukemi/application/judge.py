"""``ukemi judge evaluate``: judge one submission in the sandbox (spec 8.3).

The submission is read as data: changed paths come from ``git diff --raw`` and file contents
from the object database, never from a checkout. Only allowed source files enter the
evaluation tree, the environment is built from the exercise tree alone, and every line of
participant code runs in the sandbox.
"""

from __future__ import annotations

import hashlib
import re
import shlex
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pydantic import ValidationError

from ukemi.application.evaluation import copy_tree, delete_files, write_files
from ukemi.application.publish import EXERCISE_JSON, SEAL_FILE
from ukemi.application.start import answer_branch, start_subject
from ukemi.config import pytest_arguments
from ukemi.contracts.exercise import ExerciseFile
from ukemi.contracts.records import ResultRecord
from ukemi.contracts.seal import SealContents
from ukemi.domain import verdict as verdicts
from ukemi.domain.errors import ConfigError, ForgeError, SandboxError, SecurityViolationError
from ukemi.domain.models import ChangedPath, ChangeStatus, Verdict, VerdictReason
from ukemi.domain.privacy import pseudonym
from ukemi.domain.submission import SubmissionPolicy, classify_changes, new_suspicions

if TYPE_CHECKING:
    from datetime import datetime

    from ukemi.ports.clock import Clock
    from ukemi.ports.crypto import Crypto
    from ukemi.ports.forge import Forge, PullRequest
    from ukemi.ports.sandbox import Sandbox, SandboxEnvironment
    from ukemi.ports.vcs import Vcs

CLOSED_JUDGING_GRACE: Final = timedelta(hours=48)
MAX_DURATION_MIN: Final = 10_080
_EXERCISE_BRANCH: Final = re.compile(r"^exercise/(\d{4}-W\d{2}-[0-9a-f]{4})$")


@dataclass(frozen=True, slots=True)
class EvaluateRequest:
    """One submission to judge.

    Attributes:
        pull: The pull request, as the forge reports it.
        attempt: Number of the attempt this judging would consume (judged so far plus one).
        identity: age identity of the judge environment (read once, never passed on).
        salt: Pseudonym salt of the judge environment.
    """

    pull: PullRequest
    attempt: int
    identity: str = field(repr=False)
    salt: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class Evaluation:
    """The result record plus the paths behind a ``not_judged`` verdict, for the comment."""

    record: ResultRecord
    forbidden_paths: tuple[str, ...] = ()
    suspicions: tuple[str, ...] = ()


class EvaluateSubmission:
    """Use case behind the evaluate job."""

    def __init__(
        self,
        forge: Forge,
        vcs: Vcs,
        sandbox: Sandbox,
        crypto: Crypto,
        clock: Clock,
        work_root: Path,
    ) -> None:
        """Inject the ports; ``work_root`` is a private scratch directory."""
        self._forge = forge
        self._vcs = vcs
        self._sandbox = sandbox
        self._crypto = crypto
        self._clock = clock
        self._work_root = work_root

    def execute(self, request: EvaluateRequest) -> Evaluation:
        """Judge the submission.

        Raises:
            SecurityViolationError: The seal does not decrypt, or the existing tests differ from
                their sealed fingerprints.
            ForgeError: The pull request does not target an exercise branch.
        """
        pull = request.pull
        repo = self._forge.repository_path
        exercise = self._exercise(repo, pull)
        now = self._clock.now()
        record = _RecordFactory(exercise, pull, request, now)
        early = self._precheck(exercise, pull, request.attempt, now)
        if early is not None:
            return Evaluation(record.build(verdicts.not_judged(early, 0), None))
        start = self._forge.bot_commit(pull.head_branch, start_subject(exercise.id, pull.author))
        if start is None:
            return Evaluation(
                record.build(verdicts.not_judged(VerdictReason.NO_START_COMMIT, 0), None)
            )
        policy = SubmissionPolicy(exercise.environment.sources, exercise.environment.test_paths)
        decision = classify_changes(
            self._vcs.changed_paths(repo, pull.base_sha, pull.head_sha), policy
        )
        if decision.forbidden:
            verdict = verdicts.not_judged(VerdictReason.FORBIDDEN_FILE, 0)
            paths = tuple(path for path, _ in decision.forbidden)
            return Evaluation(record.build(verdict, start.committed_at), forbidden_paths=paths)
        suspicions = self._suspicions(repo, pull, decision.allowed, policy)
        if suspicions:
            verdict = verdicts.not_judged(VerdictReason.SUSPICIOUS_CODE, 0)
            return Evaluation(record.build(verdict, start.committed_at), suspicions=suspicions)
        seal = self._unseal(repo, pull.base_sha, request.identity, exercise.id)
        verdict = self._run(repo, pull, exercise, seal, decision.allowed)
        return Evaluation(record.build(verdict, start.committed_at))

    # ------------------------------------------------------------------ steps

    def _exercise(self, repo: Path, pull: PullRequest) -> ExerciseFile:
        match = _EXERCISE_BRANCH.match(pull.base_branch)
        if match is None:
            raise ForgeError(f"not an exercise branch: {pull.base_branch!r}")
        raw = self._vcs.read_file(repo, pull.base_sha, EXERCISE_JSON)
        if raw is None:
            raise ForgeError(f"{EXERCISE_JSON} is missing on {pull.base_branch}")
        try:
            exercise = ExerciseFile.model_validate_json(raw, strict=True)
        except ValidationError as err:
            raise ConfigError(f"{EXERCISE_JSON} is invalid: {err.error_count()} errors") from err
        if exercise.id != match.group(1):
            raise SecurityViolationError("exercise.json does not match its branch")
        return exercise

    def _precheck(
        self, exercise: ExerciseFile, pull: PullRequest, attempt: int, now: datetime
    ) -> VerdictReason | None:
        if pull.head_branch != answer_branch(exercise.id, pull.author):
            raise ForgeError("the head branch does not belong to the pull request author")
        if pull.draft:
            return VerdictReason.DRAFT
        if now > exercise.closes_at + CLOSED_JUDGING_GRACE:
            return VerdictReason.EXERCISE_ARCHIVED
        if attempt > exercise.max_attempts:
            return VerdictReason.NO_ATTEMPTS_LEFT
        return None

    def _suspicions(
        self,
        repo: Path,
        pull: PullRequest,
        allowed: tuple[ChangedPath, ...],
        policy: SubmissionPolicy,
    ) -> tuple[str, ...]:
        found: set[str] = set()
        for change in allowed:
            if change.status is ChangeStatus.DELETED or not change.path.endswith(".py"):
                continue
            after = self._vcs.read_file(repo, pull.head_sha, change.path) or b""
            before = self._vcs.read_file(repo, pull.base_sha, change.path)
            found.update(
                new_suspicions(
                    before.decode("utf-8", "replace") if before is not None else None,
                    after.decode("utf-8", "replace"),
                    policy.test_paths,
                )
            )
        return tuple(sorted(found))

    def _unseal(self, repo: Path, base_sha: str, identity: str, exercise_id: str) -> SealContents:
        sealed = self._vcs.read_file(repo, base_sha, SEAL_FILE)
        if sealed is None:
            raise SecurityViolationError("the seal is missing from the exercise branch")
        plaintext = self._crypto.unseal(sealed, identity)
        seal = SealContents.model_validate_json(plaintext, strict=True)
        if seal.exercise_id != exercise_id:
            raise SecurityViolationError("the seal belongs to another exercise")
        return seal

    def _run(
        self,
        repo: Path,
        pull: PullRequest,
        exercise: ExerciseFile,
        seal: SealContents,
        allowed: tuple[ChangedPath, ...],
    ) -> Verdict:
        environment = exercise.environment
        scratch = Path(tempfile.mkdtemp(prefix="judge-", dir=self._work_root))
        try:
            base_tree = scratch / "exercise"
            self._vcs.export_tree(repo, pull.base_sha, base_tree)
            _verify_fingerprints(base_tree, seal.existing_test_fingerprints)
            eval_tree = scratch / "evaluation"
            copy_tree(base_tree, eval_tree)
            written = [
                (c.path, self._vcs.read_file(repo, pull.head_sha, c.path) or b"")
                for c in allowed
                if c.status is not ChangeStatus.DELETED
            ]
            write_files(eval_tree, written, environment.sources)
            deleted = [c.path for c in allowed if c.status is ChangeStatus.DELETED]
            delete_files(eval_tree, deleted, environment.sources)
            write_files(eval_tree, seal.hidden_tests.items(), environment.test_paths)
            return self._judge(base_tree, eval_tree, exercise, seal)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def _judge(
        self, base_tree: Path, eval_tree: Path, exercise: ExerciseFile, seal: SealContents
    ) -> Verdict:
        environment = exercise.environment
        base_args = pytest_arguments(exercise.test_command) or ()
        timeout = environment.test_timeout_minutes * 60.0
        install = tuple(shlex.split(environment.install))
        for attempt in range(2):  # an infrastructure error is retried once
            try:
                env = self._sandbox.prepare(base_tree, install)
                return self._evaluate(
                    eval_tree, env, base_args, timeout, environment.test_paths, seal
                )
            except SandboxError:
                if attempt == 1:
                    break
        return verdicts.not_judged(VerdictReason.INFRASTRUCTURE_ERROR, len(seal.hidden_test_ids))

    def _evaluate(
        self,
        eval_tree: Path,
        env: SandboxEnvironment,
        base_args: tuple[str, ...],
        timeout: float,
        test_paths: tuple[str, ...],
        seal: SealContents,
    ) -> Verdict:
        run = self._sandbox.run_pytest(eval_tree, env, (*base_args, *test_paths), timeout)
        unstable = False
        failed = verdicts.failed_hidden(run, seal.hidden_test_ids)
        if failed and not run.timed_out and not run.output_too_large:
            rerun = self._sandbox.run_pytest(eval_tree, env, (*base_args, *failed), timeout)
            run, unstable = verdicts.merge_rerun(run, rerun)
        return verdicts.judge_run(run, seal.hidden_test_ids, seal.pass_to_pass, unstable=unstable)


def _verify_fingerprints(tree: Path, expected: dict[str, str]) -> None:
    for relative, fingerprint in expected.items():
        path = tree / relative
        actual = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
        if actual != fingerprint:
            raise SecurityViolationError(
                "an existing test file differs from its sealed fingerprint"
            )


class _RecordFactory:
    def __init__(
        self, exercise: ExerciseFile, pull: PullRequest, request: EvaluateRequest, now: datetime
    ) -> None:
        self._exercise = exercise
        self._pull = pull
        self._participant = pseudonym(request.salt, pull.author)
        self._attempt = min(request.attempt, 10)
        self._now = now

    def build(self, verdict: Verdict, started_at: datetime | None) -> ResultRecord:
        minutes = 0
        if started_at is not None:
            minutes = int((self._now - started_at).total_seconds() // 60)
        return ResultRecord(
            exercise_id=self._exercise.id,
            module=self._exercise.module,
            type=self._exercise.type,
            difficulty=self._exercise.difficulty,
            participant=self._participant,
            attempt=self._attempt,
            head_sha=self._pull.head_sha,
            outcome=verdict.outcome,
            reason=verdict.reason,
            hidden_passed=verdict.hidden_passed,
            hidden_total=verdict.hidden_total,
            regressions=verdict.regressions,
            duration_min=max(0, min(MAX_DURATION_MIN, minutes)),
            flags=tuple(sorted(verdict.flags)),
            judged_at=self._now,
        )
