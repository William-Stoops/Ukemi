"""``ukemi generate`` for injected bugs: no AI needed (spec 7.3).

1. Enumerate mutation sites on covered lines of the chosen module, in seeded random order.
2. Apply one mutation and run the tests covering its line, on the runner (the product's own
   code, deterministically edited; no generated code). Keep the mutant if 1 to 5 tests detect it.
3. Build the participant's copy: cleaned tree, mutation applied, detecting tests removed. The
   original test files become the hidden suite.
4. Validate the candidate in the sandbox (``validate.py``); try the next mutant on failure.
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from ukemi.application._text import render
from ukemi.application.validate import ValidateCandidate
from ukemi.contracts.seal import GenerationInfo
from ukemi.domain import checks, mutation, nodeids, profiling, selection
from ukemi.domain.diffs import unified_diff
from ukemi.domain.errors import CheckFailedError, GenerationFailedError
from ukemi.domain.models import (
    ExerciseSpec,
    ExerciseType,
    HiddenSuite,
    ReferenceChange,
    TestOutcome,
)
from ukemi.domain.publication import removed_from_copy
from ukemi.ports.tests import PytestRequest

if TYPE_CHECKING:
    from ukemi.application.analyze import Analysis
    from ukemi.application.run_report import RunReportBuilder
    from ukemi.config import UkemiConfig
    from ukemi.domain.models import ModuleProfile, TestRunResult
    from ukemi.ports.clock import RandomSource
    from ukemi.ports.tests import TestRunner

MAX_MUTANTS_SCREENED: Final = 40
MIN_MUTANT_TIMEOUT_S: Final = 30.0
MUTANT_TIMEOUT_FACTOR: Final = 10.0
MAX_TITLE: Final = 120
MAX_SYMPTOMS: Final = 5


@dataclass(frozen=True, slots=True)
class Mutant:
    """A screened mutant: the site, the mutated module, the tests that detect it."""

    site: mutation.MutationSite
    mutated_source: str
    detecting: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ExerciseBundle:
    """Everything publication needs; ``tree`` is the participant's copy on disk."""

    spec: ExerciseSpec
    tree: Path
    hidden: HiddenSuite
    reference: ReferenceChange
    debrief: str
    seed: str
    flaky: frozenset[str]
    generation: GenerationInfo | None = None


class GenerateInjectedBug:
    """Use case producing one validated injected-bug exercise."""

    def __init__(
        self,
        runner: TestRunner,
        validator: ValidateCandidate,
        random_source: RandomSource,
        work_root: Path,
    ) -> None:
        """Inject the ports; ``work_root`` is a private scratch directory."""
        self._runner = runner
        self._validator = validator
        self._random = random_source
        self._work_root = work_root

    def execute(
        self,
        analysis: Analysis,
        config: UkemiConfig,
        iso_year: int,
        iso_week: int,
        report: RunReportBuilder,
        nonce: str,
    ) -> ExerciseBundle:
        """Screen mutants of the chosen module, then validate survivors in the sandbox.

        ``nonce``, drawn at random for this generation, makes its exercise id unique.

        Raises:
            GenerationFailedError: No module was drawn, or no mutant survived screening and
                validation within ``generation.max_candidates``.
        """
        chosen = analysis.chosen
        if chosen is None:
            raise GenerationFailedError("select", "no eligible module")
        exercise_id = selection.exercise_id(analysis.seed, chosen.path, iso_year, iso_week, nonce)
        mutants, screened = self._screen(analysis, config, chosen, report)
        if not mutants:
            raise GenerationFailedError("mutate", _no_mutant_reason(chosen.path, screened))
        for mutant in mutants:
            candidate = report.count_candidate()
            bundle = self._build(analysis, config, chosen, mutant, exercise_id)
            try:
                with report.stage("validate", candidate):
                    hidden = self._validator.execute(
                        bundle.tree,
                        bundle.hidden,
                        bundle.reference,
                        config,
                        analysis.inventory.flaky,
                    )
            except CheckFailedError:
                shutil.rmtree(bundle.tree, ignore_errors=True)
                continue
            return _with_hidden(bundle, hidden)
        raise GenerationFailedError(
            "validate", f"all {len(mutants)} candidates failed validation in the sandbox"
        )

    # ------------------------------------------------------------------ screening

    def _screen(
        self,
        analysis: Analysis,
        config: UkemiConfig,
        chosen: ModuleProfile,
        report: RunReportBuilder,
    ) -> tuple[list[Mutant], int]:
        """Return the mutants detected by 1 to 5 tests, and how many mutants were run."""
        module_file = analysis.tree / chosen.path
        source = module_file.read_text(encoding="utf-8")
        usable = analysis.inventory.stable_ids
        file_coverage = analysis.coverage.get(chosen.path)
        contexts = file_coverage.contexts if file_coverage else {}
        covered = profiling.covered_lines(contexts, usable)
        with report.stage("mutate"):
            sites = mutation.find_sites(source, covered)
        stream = self._random.stream(
            selection.derived_seed(analysis.seed, f"mutation:{chosen.path}")
        )
        ordered = stream.shuffled(sites)
        average = analysis.inventory.duration_s / max(1, len(analysis.inventory.test_ids))
        survivors: list[Mutant] = []
        screened = 0
        for site in ordered[:MAX_MUTANTS_SCREENED]:
            tests = _hideable(contexts.get(site.line, frozenset()) & usable, config.tests.paths)
            if not tests:
                continue
            screened += 1
            mutated = mutation.apply_mutation(source, site)
            timeout = max(MIN_MUTANT_TIMEOUT_S, MUTANT_TIMEOUT_FACTOR * average * len(tests) + 20)
            try:
                module_file.write_text(mutated, encoding="utf-8")
                run = self._runner.run(
                    analysis.tree,
                    analysis.environment,
                    PytestRequest((*config.pytest_args, *tests), timeout),
                )
            finally:
                module_file.write_text(source, encoding="utf-8")
            detecting = _detecting(run, tests)
            if not run.timed_out and checks.detectors_acceptable(len(detecting)):
                survivors.append(Mutant(site, mutated, detecting))
                if len(survivors) >= config.generation.max_candidates:
                    break
        return survivors, screened

    # ------------------------------------------------------------------ building

    def _build(
        self,
        analysis: Analysis,
        config: UkemiConfig,
        chosen: ModuleProfile,
        mutant: Mutant,
        exercise_id: str,
    ) -> ExerciseBundle:
        tree = Path(tempfile.mkdtemp(prefix="exercise-", dir=self._work_root))
        clean_copy(analysis.tree, analysis.tracked_files, tree, config.exclude)
        original = (analysis.tree / chosen.path).read_text(encoding="utf-8")
        (tree / chosen.path).write_text(mutant.mutated_source, encoding="utf-8")
        locations = [nodeids.parse_test_id(test_id) for test_id in mutant.detecting]
        hidden_files: list[tuple[str, str]] = []
        docstrings: dict[tuple[tuple[str, ...], str], str] = {}
        for file, targets in nodeids.group_by_file(locations).items():
            content = (analysis.tree / file).read_text(encoding="utf-8")
            hidden_files.append((file, content))
            docstrings.update(nodeids.docstrings_of_tests(content))
            stripped = nodeids.remove_test_functions(content, targets)
            (tree / file).write_text(stripped, encoding="utf-8")
        diff = unified_diff(chosen.path, mutant.mutated_source, original)
        files, lines = checks.diff_stats(diff)
        reference = ReferenceChange(diff, files, lines)
        title, ticket = _ticket(chosen.path, mutant.detecting, docstrings)
        spec = ExerciseSpec(
            id=exercise_id,
            type=ExerciseType.INJECTED_BUG,
            module=chosen.path,
            title=title,
            ticket=ticket,
            difficulty=checks.difficulty_for(len(files), lines),
            target_minutes=config.exercises.target_minutes,
            max_attempts=config.exercises.max_attempts,
        )
        debrief = render(
            "debrief_injected_bug.md.j2",
            title=title,
            module=chosen.path,
            line=mutant.site.line,
            description=mutant.site.description,
            reference_diff=diff.rstrip("\n"),
            detecting=len(mutant.detecting),
        )
        hidden = HiddenSuite(
            files=tuple(sorted(hidden_files)),
            test_ids=mutant.detecting,
            fail_to_pass=mutant.detecting,
            pass_to_pass=(),
        )
        return ExerciseBundle(
            spec, tree, hidden, reference, debrief, analysis.seed, analysis.inventory.flaky
        )


def _no_mutant_reason(path: str, screened: int) -> str:
    if screened == 0:
        return f"{path} has no mutation site on lines covered by test functions"
    return f"none of the {screened} mutants screened in {path} was detected by 1 to 5 tests"


def _hideable(tests: frozenset[str], test_paths: tuple[str, ...]) -> tuple[str, ...]:
    """Tests that can become hidden: test functions in test files, never doctests in sources."""
    found = []
    for test_id in tests:
        try:
            location = nodeids.parse_test_id(test_id)
        except nodeids.TestIdError:
            continue
        if profiling.is_test_file(location.file, test_paths) and location.function.isidentifier():
            found.append(test_id)
    return tuple(sorted(found))


def _detecting(run: TestRunResult, tests: tuple[str, ...]) -> tuple[str, ...]:
    outcomes = run.as_dict()
    bad = {TestOutcome.FAILED, TestOutcome.ERROR, None}
    return tuple(t for t in tests if outcomes.get(t) in bad)


def _with_hidden(bundle: ExerciseBundle, hidden: HiddenSuite) -> ExerciseBundle:
    return ExerciseBundle(
        bundle.spec, bundle.tree, hidden, bundle.reference, bundle.debrief, bundle.seed,
        bundle.flaky,
    )  # fmt: skip


def clean_copy(
    source: Path, tracked: tuple[str, ...], dest: Path, exclude: tuple[str, ...]
) -> None:
    """Copy the tracked files of the product, minus the cleaning list (spec 7.4, step 3)."""
    for relative in tracked:
        if removed_from_copy(relative, exclude):
            continue
        origin = source / relative
        if origin.is_symlink() or not origin.is_file():
            continue
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origin, target)


def _ticket(
    module: str,
    detecting: tuple[str, ...],
    docstrings: dict[tuple[tuple[str, ...], str], str],
) -> tuple[str, str]:
    area = module.rsplit("/", 1)[-1].removesuffix(".py").replace("_", " ")
    symptoms: list[str] = []
    for test_id in detecting:
        location = nodeids.parse_test_id(test_id)
        text = docstrings.get((location.classes, location.function)) or nodeids.humanize(test_id)
        if text not in symptoms:
            symptoms.append(text)
    symptoms = symptoms[:MAX_SYMPTOMS]
    title = f"Broken behaviour in {area}: {symptoms[0]}"[:MAX_TITLE]
    return title, render("ticket_injected_bug.md.j2", area=area, symptoms=symptoms)
