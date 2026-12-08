"""``ukemi try``: the whole cycle on a local forge, without GitHub (spec 12.2, milestone M0).

analyze, generate (injected bug), validate in the sandbox, publish, ``/start``, submit,
judge in the sandbox, record. The submission is the operator's patch, or the reference change
when none is given (a self-test that should pass).
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from ukemi.application.judge import EvaluateRequest
from ukemi.application.run_report import RunReportBuilder
from ukemi.application.start import answer_branch
from ukemi.contracts.run_report import RunOutcome, RunReport, StageStatus
from ukemi.domain.errors import BudgetExceededError, GenerationFailedError, NotEligibleError

if TYPE_CHECKING:
    from ukemi.application.analyze import Analysis, AnalyzeRepository, AnalyzeRequest
    from ukemi.application.generate import ExerciseBundle
    from ukemi.application.judge import EvaluateSubmission, Evaluation
    from ukemi.application.publish import Publication, PublishExercise
    from ukemi.application.record import RecordResult
    from ukemi.application.start import StartAttempt
    from ukemi.ports.crypto import KeyPair
    from ukemi.ports.forge import Forge
    from ukemi.ports.vcs import Vcs


@dataclass(frozen=True, slots=True)
class TryRequest:
    """Inputs of ``ukemi try``.

    Attributes:
        analyze: What to analyze.
        submission: A unified diff to submit; None submits the reference change.
        login: The participant's login in the local forge.
        run_id: Identifier written in the run report.
    """

    analyze: AnalyzeRequest
    submission: str | None
    login: str
    run_id: str


@dataclass(frozen=True, slots=True)
class TryResult:
    """What happened, stage by stage."""

    report: RunReport
    analysis: Analysis | None
    publication: Publication | None
    evaluation: Evaluation | None
    reason: str | None = None


class ExerciseGenerator(Protocol):
    """Produces a publishable exercise from an analysis: an injected bug or a change request."""

    def __call__(self, analysis: Analysis, report: RunReportBuilder) -> ExerciseBundle:
        """Generate, validate and return the exercise, or raise to publish nothing."""
        ...


@dataclass(frozen=True, slots=True)
class LocalCycleUseCases:
    """The use cases ``ukemi try`` chains."""

    analyze: AnalyzeRepository
    generate: ExerciseGenerator
    publish: PublishExercise
    start: StartAttempt
    evaluate: EvaluateSubmission
    record: RecordResult


class RunLocalCycle:
    """Use case behind ``ukemi try``."""

    def __init__(
        self, use_cases: LocalCycleUseCases, forge: Forge, vcs: Vcs, work_root: Path
    ) -> None:
        """Inject the use cases and the local forge."""
        self._uc = use_cases
        self._forge = forge
        self._vcs = vcs
        self._work_root = work_root

    def execute(self, request: TryRequest, keys: KeyPair, salt: bytes) -> TryResult:
        """Run the cycle; a run without eligible module or valid mutant publishes nothing."""
        report = RunReportBuilder(request.run_id)
        config = request.analyze.config
        try:
            with report.stage("analyze"):
                analysis = self._uc.analyze.execute(request.analyze)
        except NotEligibleError as err:
            return TryResult(
                report.build(RunOutcome.NOTHING_PUBLISHED, None), None, None, None, str(err)
            )
        report.set_environment(analysis.environment.python_version, analysis.environment.packages)
        try:
            bundle = self._uc.generate(analysis, report)
        except GenerationFailedError as err:
            report.add(err.stage, StageStatus.FAILED, 0.0, reason=err.reason)
            return TryResult(
                report.build(RunOutcome.NOTHING_PUBLISHED, None), analysis, None, None, str(err)
            )
        except BudgetExceededError as err:
            report.add("budget", StageStatus.FAILED, 0.0, reason=str(err))
            return TryResult(
                report.build(RunOutcome.NOTHING_PUBLISHED, None), analysis, None, None, str(err)
            )
        with report.stage("publish"):
            publication = self._uc.publish.execute(bundle, config, keys.public)
        evaluation = self._submit_and_judge(request, bundle, publication, keys, salt)
        return TryResult(
            report.build(RunOutcome.PUBLISHED, bundle.spec.id), analysis, publication, evaluation
        )

    def _submit_and_judge(
        self,
        request: TryRequest,
        bundle: ExerciseBundle,
        publication: Publication,
        keys: KeyPair,
        salt: bytes,
    ) -> Evaluation:
        exercise = publication.exercise
        self._uc.start.execute(
            exercise, request.login, publication.issue_number, str(self._forge.repository_path)
        )
        branch = answer_branch(exercise.id, request.login)
        scratch = Path(tempfile.mkdtemp(prefix="submission-", dir=self._work_root))
        try:
            self._forge.export_branch(branch, scratch)
            self._vcs.apply_patch(scratch, request.submission or bundle.reference.diff)
            self._forge.commit_tree(branch, scratch, "solve the exercise", request.login)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        pull = self._forge.open_pull_request(branch, exercise.branch, request.login)
        evaluation = self._uc.evaluate.execute(
            EvaluateRequest(pull=pull, attempt=1, identity=keys.secret, salt=salt)
        )
        self._uc.record.execute(evaluation.record.to_json(), pull.number, exercise.max_attempts)
        return evaluation
