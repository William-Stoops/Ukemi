"""Local drills: attempts on an exercise already published in a local forge.

``ukemi try`` generates, publishes and self-tests an exercise in one run. The pre-registered test
of drills without an assistant (docs/findings/2026-12-10-preregistration-drills-without-
assistant.md) needs more: several participants open the same exercise, solve it later, and are
judged against it without generating it again, since AI generation does not repeat. This use
case does that on the local forge ``ukemi try --drill`` leaves behind, through the same start,
judge and record steps as the GitHub flow: the start commit is the trusted start time, the
sealed hidden tests decide, and every participant keeps at most ``max_attempts`` judged
attempts.
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import ValidationError

from ukemi.application.judge import EvaluateRequest
from ukemi.application.publish import DRILL_SLOT_MINUTES, EXERCISE_JSON
from ukemi.application.start import answer_branch, start_subject
from ukemi.contracts import parse_record
from ukemi.contracts.exercise import ExerciseFile
from ukemi.contracts.records import ResultRecord
from ukemi.domain.errors import ConfigError, ForgeError, VcsError
from ukemi.domain.models import VerdictOutcome
from ukemi.domain.privacy import pseudonym

if TYPE_CHECKING:
    from collections.abc import Collection
    from datetime import datetime

    from ukemi.application.judge import EvaluateSubmission, Evaluation
    from ukemi.application.record import RecordResult
    from ukemi.application.start import Start, StartAttempt
    from ukemi.ports.forge import Forge
    from ukemi.ports.store import ResultStore
    from ukemi.ports.vcs import Vcs


@dataclass(frozen=True, slots=True)
class Judgment:
    """A submission's result, timed from the participant's start commit."""

    record: ResultRecord
    elapsed: timedelta

    @property
    def within_slot(self) -> bool:
        """Judged at most ``DRILL_SLOT_MINUTES`` after the start, to the second."""
        return self.elapsed <= timedelta(minutes=DRILL_SLOT_MINUTES)


@dataclass(frozen=True, slots=True)
class Timeline:
    """When a participant opened the exercise, then each judgment in order."""

    login: str
    opened_at: datetime
    judgments: tuple[Judgment, ...]


class RunDrill:
    """Start and judge attempts of a published exercise, any number of participants."""

    def __init__(
        self,
        forge: Forge,
        vcs: Vcs,
        start: StartAttempt,
        evaluate: EvaluateSubmission,
        record: RecordResult,
        store: ResultStore,
        work_root: Path,
    ) -> None:
        """Inject the local forge, its result store and the use cases of the GitHub flow."""
        self._forge = forge
        self._vcs = vcs
        self._start = start
        self._evaluate = evaluate
        self._record = record
        self._store = store
        self._work_root = work_root

    def exercise(self, exercise_id: str) -> ExerciseFile:
        """The published ``exercise.json`` of ``exercise_id`` (see ``published_exercise``)."""
        return published_exercise(self._forge, self._vcs, exercise_id)

    def start(self, exercise_id: str, login: str) -> Start:
        """Open the exercise for ``login``: the answer branch and its start commit (idempotent).

        Raises:
            ForgeError: Invalid login.
            ConfigError: No such exercise.
        """
        exercise = self.exercise(exercise_id)
        return self._start.execute(exercise, login, None, str(self._forge.repository_path))

    def submit(
        self, exercise_id: str, login: str, patch: str, identity: str, salt: bytes
    ) -> Evaluation:
        """Judge ``patch``, a diff against the exercise branch, as the next attempt of ``login``.

        Each attempt replaces the previous one on the answer branch, as a new push would.

        Raises:
            ConfigError: No such exercise, ``login`` has not started it, or the patch does not
                apply to the exercise branch.
            SecurityViolationError: The seal does not decrypt with ``identity``.
        """
        exercise = self.exercise(exercise_id)
        branch = answer_branch(exercise.id, login)
        if self._forge.bot_commit(branch, start_subject(exercise.id, login)) is None:
            raise ConfigError(f"{login} has not started {exercise.id}: run `ukemi drill start`")
        attempt = self.next_attempt(exercise.id, pseudonym(salt, login))
        scratch = Path(tempfile.mkdtemp(prefix="drill-", dir=self._work_root))
        try:
            self._forge.export_branch(exercise.branch, scratch)
            try:
                self._vcs.apply_patch(scratch, patch)
            except VcsError as err:
                raise ConfigError("the patch does not apply to the exercise branch") from err
            self._forge.commit_tree(branch, scratch, f"attempt {attempt}", login)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        pull = self._forge.open_pull_request(branch, exercise.branch, login)
        evaluation = self._evaluate.execute(
            EvaluateRequest(pull=pull, attempt=attempt, identity=identity, salt=salt)
        )
        self._record.execute(evaluation.record.to_json(), pull.number, exercise.max_attempts)
        return evaluation

    def timelines(
        self, exercise_id: str, salt: bytes, exclude: Collection[str] = ()
    ) -> tuple[Timeline, ...]:
        """Every participant who opened ``exercise_id``, by login, except ``exclude``.

        The opening is the start commit and each submission is timed by the judge
        (``judged_at``), so the times come from the forge and the result store, not from a
        clock the participant controls.
        """
        records = [
            record
            for record in map(parse_record, self._store.read_all())
            if isinstance(record, ResultRecord) and record.exercise_id == exercise_id
        ]
        prefix = f"answer/{exercise_id}/"
        found: list[Timeline] = []
        for branch in self._forge.branch_names(prefix):
            login = branch.removeprefix(prefix)
            start = self._forge.bot_commit(branch, start_subject(exercise_id, login))
            if login in exclude or start is None:
                continue
            participant = pseudonym(salt, login)
            mine = sorted(
                (record for record in records if record.participant == participant),
                key=lambda record: record.judged_at,
            )
            judgments = tuple(Judgment(r, r.judged_at - start.committed_at) for r in mine)
            found.append(Timeline(login, start.committed_at, judgments))
        return tuple(found)

    def next_attempt(self, exercise_id: str, participant: str) -> int:
        """1 plus the attempts already judged; one that was not judged consumes none."""
        judged = 0
        for line in self._store.read_all():
            record = parse_record(line)
            if (
                isinstance(record, ResultRecord)
                and record.exercise_id == exercise_id
                and record.participant == participant
                and record.outcome is not VerdictOutcome.NOT_JUDGED
            ):
                judged += 1
        return judged + 1


def published_exercise(forge: Forge, vcs: Vcs, exercise_id: str) -> ExerciseFile:
    """The ``exercise.json`` published on ``exercise/<exercise_id>``.

    Raises:
        ConfigError: No such exercise, or its exercise.json does not validate.
        ForgeError: The exercise branch has no exercise.json.
    """
    head = forge.branch(f"exercise/{exercise_id}")
    if head is None:
        raise ConfigError(f"no exercise {exercise_id} in this forge")
    raw = vcs.read_file(forge.repository_path, head.sha, EXERCISE_JSON)
    if raw is None:
        raise ForgeError(f"{EXERCISE_JSON} is missing on exercise/{exercise_id}")
    try:
        return ExerciseFile.model_validate_json(raw, strict=True)
    except ValidationError as err:
        raise ConfigError(f"{EXERCISE_JSON} is invalid: {err.error_count()} errors") from err
