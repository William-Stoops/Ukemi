"""Generate a change-request exercise with the AI (spec 7.2, candidate loop of spec 5.5).

build_context, then for each candidate: propose (P1, reused until its ideas run out), filter,
write_tests (P2, checks C2 and C7), write_reference (P3, checks C1 and C6), validate in the
sandbox (C2 to C5, C8), then the ticket (P4, check C9), the review in a fresh context (P6,
check C10), the blind solve (P7, a signal of agent solvability recorded in the seal) and the
debrief (P5).

The first candidate that passes every check wins. A provider error or a failed check discards
the candidate; the budget running out ends the loop. Nothing here runs generated code:
validation and the blind solve go through the Sandbox port only (SEC-07).
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel

from ukemi.application.generate import ExerciseBundle, clean_copy
from ukemi.contracts.seal import GenerationInfo
from ukemi.domain import change_request, selection
from ukemi.domain.checks import diff_stats, difficulty_for
from ukemi.domain.context_pack import SourceFile, assemble, wrap
from ukemi.domain.errors import CheckFailedError, GenerationFailedError, ProviderError
from ukemi.domain.models import (
    Difficulty,
    ExerciseSpec,
    ExerciseType,
    HiddenSuite,
    ReferenceChange,
)
from ukemi.prompts import PROMPTS, render
from ukemi.prompts.schema import (
    ChangeIdea,
    Debrief,
    HiddenTests,
    ProposedChanges,
    ReferenceEdits,
    ReviewV2,
    Ticket,
)

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from ukemi.application.ai import BudgetedLlm
    from ukemi.application.analyze import Analysis
    from ukemi.application.context import BuildContextPack
    from ukemi.application.run_report import RunReportBuilder, StageNote
    from ukemi.application.validate import ValidateCandidate
    from ukemi.config import UkemiConfig


@dataclass(frozen=True, slots=True)
class ValidatedChange:
    """A change request that passed every automatic check so far."""

    exercise_id: str
    module: str
    idea: ChangeIdea
    tree: Path
    hidden: HiddenSuite
    reference: ReferenceChange
    difficulty: Difficulty
    prompt_versions: dict[str, int]
    ticket: Ticket
    debrief: str
    review_scores: dict[str, int]
    blind_solve: str


@dataclass(frozen=True, slots=True)
class ChangeRequestRun:
    """Inputs of one generation run."""

    analysis: Analysis
    config: UkemiConfig
    iso_year: int
    iso_week: int
    past_titles: tuple[str, ...]
    # Drawn at random for each run: it marks the untrusted context in the prompts, and makes
    # the exercise id unique (Q-33).
    nonce: str
    blind_solve: bool = True
    # Only an exercise of this difficulty is kept. P1's wording cannot change without the
    # golden set (prompts/CHANGELOG.md), so its ideas are tried in the order their estimated
    # size fits, and a reference of another size is rejected before validation.
    difficulty: Difficulty | None = None


class GenerateChangeRequest:
    """Use case running the candidate loop for one module."""

    def __init__(
        self,
        llm: BudgetedLlm,
        context: BuildContextPack,
        validator: ValidateCandidate,
        work_root: Path,
    ) -> None:
        """Inject the budgeted AI, the context builder and the sandbox validator."""
        self._llm = llm
        self._context = context
        self._validator = validator
        self._work_root = work_root

    def execute(self, run: ChangeRequestRun, report: RunReportBuilder) -> ValidatedChange:
        """Return the first candidate that passes every check.

        Raises:
            GenerationFailedError: No module was drawn, or no candidate survived.
            BudgetExceededError: The AI budget ran out; nothing is published.
            SecurityViolationError: The context pack holds a secret.
        """
        chosen = run.analysis.chosen
        if chosen is None:
            raise GenerationFailedError("select", "no eligible module")
        with report.stage("build_context"):
            _, wrapped = self._context.execute(run.analysis, run.config, chosen.path, run.nonce)
        tree = Path(tempfile.mkdtemp(prefix="change-", dir=self._work_root))
        clean_copy(run.analysis.tree, run.analysis.tracked_files, tree, run.config.exclude)
        loop = _Loop(self._llm, self._validator, run, report, chosen.path, wrapped, tree)
        try:
            return loop.run()
        except BaseException:
            shutil.rmtree(tree, ignore_errors=True)
            raise


class _Loop:
    """State of one candidate loop: ideas waiting, titles tried."""

    def __init__(
        self,
        llm: BudgetedLlm,
        validator: ValidateCandidate,
        run: ChangeRequestRun,
        report: RunReportBuilder,
        module: str,
        context: str,
        tree: Path,
    ) -> None:
        self.llm = llm
        self.validator = validator
        self.run_ = run
        self.report = report
        self.module = module
        self.context = context
        self.tree = tree
        self.queue: list[ChangeIdea] = []
        self.tried: list[str] = []

    def stage(self, name: str, candidate: int) -> AbstractContextManager[StageNote]:
        return self.report.stage(
            name,
            candidate,
            spent=lambda: self.llm.spent_eur,
            repairs=lambda: self.llm.repair_calls,
        )

    def ceiling(self, prompt_id: str) -> int:
        """The output ceiling of a prompt: spec 9.3, raised when the model reasons (Q-31)."""
        return max(PROMPTS[prompt_id].max_output_tokens, self.run_.config.ai.output_floor)

    def ask[T: BaseModel](self, prompt_id: str, output: type[T], **variables: object) -> T:
        spec = PROMPTS[prompt_id]
        prompt = render(prompt_id, context=self.context, nonce=self.run_.nonce, **variables)
        completion = self.llm.complete(
            prompt, output, temperature=spec.temperature, max_output_tokens=self.ceiling(prompt_id)
        )
        return completion.output

    def next_idea(self, candidate: int) -> ChangeIdea | None:
        if not self.queue:
            with self.stage("propose", candidate):
                proposed = self.ask(
                    "P1",
                    ProposedChanges,
                    module=self.module,
                    past_titles=[*self.run_.past_titles, *self.tried],
                )
            self.queue = list(proposed.ideas)
        past = (*self.run_.past_titles, *self.tried)
        target = self.run_.difficulty
        if target is not None:  # ideas whose estimated size fits first, in P1's order
            self.queue.sort(key=lambda idea: difficulty_for(1, idea.estimated_lines) != target)
        while self.queue:
            idea = self.queue.pop(0)
            if change_request.idea_rejection(_facts(idea), past) is None:
                self.tried.append(idea.title)
                return idea
        return None

    def run(self) -> ValidatedChange:
        config = self.run_.config
        for _ in range(config.generation.max_candidates):
            candidate = self.report.count_candidate()
            try:
                idea = self.next_idea(candidate)
                if idea is None:
                    continue
                return self.candidate(idea, candidate)
            except (CheckFailedError, ProviderError):
                continue
        raise GenerationFailedError(
            "validate",
            f"no valid change request after {config.generation.max_candidates} candidates",
        )

    def candidate(self, idea: ChangeIdea, candidate: int) -> ValidatedChange:
        config = self.run_.config
        with self.stage("write_tests", candidate):
            hidden = self.ask("P2", HiddenTests, idea=idea.model_dump())
            files = tuple((f.path, f.content) for f in hidden.files)
            change_request.check_hidden_layout(files, hidden.fail_to_pass)
            change_request.check_public_interface(files)
        with self.stage("write_reference", candidate):
            edits = self.ask(
                "P3", ReferenceEdits, idea=idea.model_dump(), hidden=hidden,
                sources=list(config.sources),
            )  # fmt: skip
            diff = self._reference_diff(edits)
            change_request.check_reference_scope(diff, config.sources, config.tests.paths)
            change_request.check_reference_size(diff)
            self._check_difficulty(diff)
        with self.stage("validate", candidate):
            suite = self.validator.execute_change(
                self.tree, files, hidden.fail_to_pass, diff, config,
                self.run_.analysis.inventory.flaky,
            )  # fmt: skip
        touched, lines = diff_stats(diff)
        ticket = self._ticket(idea, files, diff, touched, lines, candidate)
        review = self._review(ticket, files, diff, candidate)
        blind = self._blind_solve(ticket, suite, candidate)
        with self.stage("write_debrief", candidate):
            debrief = self.ask(
                "P5", Debrief, module=self.module, idea=idea.model_dump(), reference_diff=diff
            )
        run = self.run_
        exercise_id = selection.exercise_id(
            run.analysis.seed, self.module, run.iso_year, run.iso_week, run.nonce
        )
        used = ("P1", "P2", "P3", "P4", "P5", "P6") + (("P7",) if self.run_.blind_solve else ())
        return ValidatedChange(
            exercise_id=exercise_id,
            module=self.module,
            idea=idea,
            tree=self.tree,
            hidden=suite,
            reference=ReferenceChange(diff, touched, lines),
            difficulty=difficulty_for(len(touched), lines),
            prompt_versions={p: PROMPTS[p].version for p in used},
            ticket=ticket,
            debrief=debrief.body,
            review_scores=review.scores(),
            blind_solve=blind,
        )

    def _check_difficulty(self, diff: str) -> None:
        """Reject a reference of another size than asked, before paying for its validation."""
        target = self.run_.difficulty
        touched, lines = diff_stats(diff)
        found = difficulty_for(len(touched), lines)
        if target is not None and found is not target:
            raise CheckFailedError("difficulty", f"the reference is {found}, not {target}")

    def _ticket(
        self,
        idea: ChangeIdea,
        files: tuple[tuple[str, str], ...],
        diff: str,
        touched: tuple[str, ...],
        lines: int,
        candidate: int,
    ) -> Ticket:
        summary = f"{lines} changed lines in {len(touched)} file(s)"
        with self.stage("write_ticket", candidate):
            ticket = self.ask(
                "P4", Ticket, idea=idea.model_dump(), reference_summary=summary,
                hidden_files=files,
            )  # fmt: skip
            change_request.check_ticket_leak(f"{ticket.title}\n{ticket.body}", files, diff)
        return ticket

    def _review(
        self, ticket: Ticket, files: tuple[tuple[str, str], ...], diff: str, candidate: int
    ) -> ReviewV2:
        """P6 in a fresh context: the module alone, not the context pack of the run."""
        target = SourceFile(self.module, (self.tree / self.module).read_text(encoding="utf-8"))
        fresh = wrap(assemble(target, [], [], None, []), self.run_.nonce)
        spec = PROMPTS["P6"]
        with self.stage("review", candidate):
            prompt = render(
                "P6", context=fresh, nonce=self.run_.nonce, ticket=_ticket_text(ticket),
                hidden_files=files, reference_diff=diff,
            )  # fmt: skip
            review = self.llm.complete(
                prompt, ReviewV2, temperature=spec.temperature,
                max_output_tokens=self.ceiling("P6"),
            ).output  # fmt: skip
            change_request.check_review(review.scores(), review.verdict)
        return review

    def _blind_solve(self, ticket: Ticket, suite: HiddenSuite, candidate: int) -> str:
        """P7: an early estimate of agent solvability (a signal, not a gate, in M1).

        Its verdict goes to the run report as counts only, so the bench can follow H6. A
        provider failure is recorded as ``"error"`` and never discards the candidate.
        """
        if not self.run_.blind_solve:
            return "skipped"
        try:
            with self.stage("blind_solve", candidate) as note:
                edits = self.ask(
                    "P7", ReferenceEdits, ticket=_ticket_text(ticket),
                    sources=list(self.run_.config.sources),
                )  # fmt: skip
                try:
                    diff = self._reference_diff(edits)
                except CheckFailedError:
                    note.reason = "agent alone: failed, its edits do not apply"
                    return "failed"
                verdict = self.validator.judge_patch(self.tree, suite, diff, self.run_.config)
                note.reason = (
                    f"agent alone: {verdict.outcome.value}, hidden tests "
                    f"{verdict.hidden_passed}/{verdict.hidden_total}, "
                    f"regressions {verdict.regressions}"
                )
                return str(verdict.outcome.value)
        except ProviderError:
            return "error"  # the stage is already recorded as failed, with the reason

    def _reference_diff(self, answer: ReferenceEdits) -> str:
        edits = [change_request.Edit(e.path, e.old_text, e.new_text) for e in answer.edits]
        originals: dict[str, str | None] = {}
        for edit in edits:
            target = self.tree / edit.path
            inside = target.resolve().is_relative_to(self.tree.resolve())
            originals[edit.path] = (
                target.read_text(encoding="utf-8") if inside and target.is_file() else None
            )
        return change_request.apply_edits(originals, edits)


def _ticket_text(ticket: Ticket) -> str:
    return f"# {ticket.title}\n\n{ticket.body}"


def _facts(idea: ChangeIdea) -> change_request.IdeaFacts:
    return change_request.IdeaFacts(
        title=idea.title,
        entry_points=tuple(idea.entry_points),
        estimated_lines=idea.estimated_lines,
        needs_new_dependency=idea.needs_new_dependency,
        needs_network=idea.needs_network,
        needs_file_io=idea.needs_file_io,
    )


def to_bundle(change: ValidatedChange, run: ChangeRequestRun, llm: BudgetedLlm) -> ExerciseBundle:
    """Turn a validated change request into what publication needs, seal metadata included."""
    config = run.config
    models = sorted({call.model for call in llm.calls if call.ok})
    spec = ExerciseSpec(
        id=change.exercise_id,
        type=ExerciseType.CHANGE_REQUEST,
        module=change.module,
        title=change.ticket.title,
        ticket=change.ticket.body,
        difficulty=change.difficulty,
        target_minutes=config.exercises.target_minutes,
        max_attempts=config.exercises.max_attempts,
    )
    generation = GenerationInfo(
        provider=config.ai.provider,
        model=", ".join(models) or config.ai.model,
        prompt_versions=change.prompt_versions,
        seed=run.analysis.seed,
        cost_eur=round(llm.spent_eur, 4),
        review_scores=change.review_scores,
        blind_solve=change.blind_solve,
    )
    return ExerciseBundle(
        spec=spec,
        tree=change.tree,
        hidden=change.hidden,
        reference=change.reference,
        debrief=change.debrief,
        seed=run.analysis.seed,
        flaky=run.analysis.inventory.flaky,
        generation=generation,
    )
