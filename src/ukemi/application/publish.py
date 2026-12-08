"""``ukemi publish``: seal the hidden tests and push the exercise branch (spec 7.4)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Final

from ukemi import __version__
from ukemi.application._text import render
from ukemi.contracts.exercise import ExerciseEnvironment, ExerciseFile
from ukemi.contracts.seal import GenerationInfo, SealContents
from ukemi.domain.errors import ForgeError, SecurityViolationError, UkemiError
from ukemi.domain.profiling import is_test_file

if TYPE_CHECKING:
    from pathlib import Path

    from ukemi.application.generate import ExerciseBundle
    from ukemi.config import UkemiConfig
    from ukemi.ports.clock import Clock
    from ukemi.ports.crypto import Crypto
    from ukemi.ports.forge import Forge

EXERCISE_LABEL: Final = "ukemi-exercise"
EXERCISE_JSON: Final = ".ukemi/exercise.json"
SEAL_FILE: Final = ".ukemi/seal.age"


@dataclass(frozen=True, slots=True)
class Publication:
    """Where an exercise was published."""

    exercise: ExerciseFile
    branch: str
    issue_number: int | None
    already_published: bool


def fingerprints(tree: Path, test_paths: tuple[str, ...]) -> dict[str, str]:
    """``sha256:<hex>`` of every test file in a tree, keyed by relative path."""
    found: dict[str, str] = {}
    for path in sorted(tree.rglob("*.py")):
        relative = path.relative_to(tree).as_posix()
        if path.is_file() and is_test_file(relative, test_paths):
            found[relative] = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    return found


class PublishExercise:
    """Use case publishing a validated exercise to the forge."""

    def __init__(self, forge: Forge, crypto: Crypto, clock: Clock) -> None:
        """Inject the ports."""
        self._forge = forge
        self._crypto = crypto
        self._clock = clock

    def execute(self, bundle: ExerciseBundle, config: UkemiConfig, recipient: str) -> Publication:
        """Write ``EXERCISE.md``, ``exercise.json`` and the seal, push, open the issue.

        Publishing an id that already exists is a no-op. On a failure after the push, the
        branch is deleted again (compensating action).

        Raises:
            SecurityViolationError: The exercise repository is not private.
            ForgeError: The forge refused an operation.
        """
        if not self._forge.is_private():
            raise SecurityViolationError("the exercise repository is not private")
        spec = bundle.spec
        branch = f"exercise/{spec.id}"
        exercise = self._exercise_file(bundle, config, branch)
        if self._forge.branch(branch) is not None:
            return Publication(exercise, branch, None, already_published=True)
        seal = SealContents(
            exercise_id=spec.id,
            hidden_tests=dict(bundle.hidden.files),
            hidden_test_ids=bundle.hidden.test_ids,
            fail_to_pass=bundle.hidden.fail_to_pass,
            pass_to_pass=bundle.hidden.pass_to_pass,
            reference_diff=bundle.reference.diff,
            debrief=bundle.debrief,
            existing_test_fingerprints=fingerprints(bundle.tree, config.tests.paths),
            generation=GenerationInfo(
                provider=None, model=None, prompt_versions={}, seed=bundle.seed, cost_eur=0.0,
                review_scores=None, blind_solve=None,
            ),
        )  # fmt: skip
        tool_dir = bundle.tree / ".ukemi"
        tool_dir.mkdir(exist_ok=True)
        (bundle.tree / EXERCISE_JSON).write_text(exercise.to_json(), encoding="utf-8")
        sealed = self._crypto.seal(seal.to_json().encode(), recipient)
        (bundle.tree / SEAL_FILE).write_bytes(sealed)
        (bundle.tree / "EXERCISE.md").write_text(
            render("exercise.md.j2", exercise=exercise, ticket=spec.ticket), encoding="utf-8"
        )
        self._forge.publish_tree(branch, bundle.tree, f"ukemi: exercise {spec.id}")
        try:
            issue = self._forge.open_issue(
                f"[Exercise {spec.id}] {spec.title}",
                render("issue.md.j2", exercise=exercise, ticket=spec.ticket),
                [EXERCISE_LABEL],
            )
        except UkemiError as err:
            self._forge.delete_branch(branch)
            raise ForgeError(f"publication of {spec.id} rolled back: {err}") from err
        return Publication(exercise, branch, issue, already_published=False)

    def _exercise_file(
        self, bundle: ExerciseBundle, config: UkemiConfig, branch: str
    ) -> ExerciseFile:
        spec = bundle.spec
        opens_at = self._clock.now()
        return ExerciseFile(
            id=spec.id,
            type=spec.type,
            module=spec.module,
            title=spec.title,
            difficulty=spec.difficulty,
            target_minutes=spec.target_minutes,
            max_attempts=spec.max_attempts,
            opens_at=opens_at,
            closes_at=opens_at + timedelta(days=config.exercises.open_days),
            branch=branch,
            test_command=config.tests.command,
            tool_version=__version__,
            environment=ExerciseEnvironment(
                python=config.python,
                install=config.install,
                sources=config.sources,
                test_paths=config.tests.paths,
                test_timeout_minutes=config.tests.timeout_minutes,
            ),
        )
