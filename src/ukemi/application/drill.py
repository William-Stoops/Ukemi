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
from typing import TYPE_CHECKING, Annotated, Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from ukemi.application._text import render
from ukemi.application.drill_answer import answer_name, script_name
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

    from ukemi.application.drill_answer import Answer
    from ukemi.application.judge import EvaluateSubmission, Evaluation
    from ukemi.application.record import RecordResult
    from ukemi.application.start import Start, StartAttempt
    from ukemi.ports.clock import Clock
    from ukemi.ports.forge import Forge
    from ukemi.ports.store import ResultStore
    from ukemi.ports.vcs import Vcs


# Two machines never agree to the second: how far a participant's clock may run ahead of
# ours, or behind the moment the bundle was made, before a declared time reads as a typo.
CLOCK_TOLERANCE: Final = timedelta(minutes=10)


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    exercise_id: str = Field(min_length=1)
    login: str = Field(min_length=1)


class _BundleIssued(_Entry):
    """A participant works from a bundle, on their own machine."""

    kind: Literal["bundle"] = "bundle"
    issued_at: AwareDatetime


class _Declared(_Entry):
    """The times a participant working from a bundle took on their own clock."""

    kind: Literal["declared"] = "declared"
    head_sha: str = Field(min_length=1)
    opened_at: AwareDatetime
    submitted_at: AwareDatetime
    # The SHA-256 of the answer file, when the times came in one: judged once, never twice.
    answer_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


_ENTRY: Final[TypeAdapter[_BundleIssued | _Declared]] = TypeAdapter(
    Annotated[_BundleIssued | _Declared, Field(discriminator="kind")]
)


@dataclass(frozen=True, slots=True)
class Bundle:
    """A participant's answer branch as a git bundle, and what to send with it."""

    start: Start
    path: Path
    instructions: Path
    script: Path


@dataclass(frozen=True, slots=True)
class ParticipantClock:
    """When a participant working from a bundle cloned it, and when they wrote their patch."""

    opened_at: datetime
    submitted_at: datetime


@dataclass(frozen=True, slots=True)
class Judgment:
    """A submission's result, and the time it took.

    ``elapsed`` runs from the start commit to the judge. It is the exercise time of a
    participant working on the forge, not of one working from a bundle: the organiser starts
    them before they clone and judges their patch when it arrives. Their time is the one they
    declared, kept apart in ``declared``.
    """

    record: ResultRecord
    elapsed: timedelta
    remote: bool = False
    declared: ParticipantClock | None = None

    @property
    def exercise_time(self) -> timedelta | None:
        """From opening to submission; None for a bundle without declared times."""
        if not self.remote:
            return self.elapsed
        if self.declared is None:
            return None
        return self.declared.submitted_at - self.declared.opened_at

    @property
    def within_slot(self) -> bool | None:
        """Submitted at most ``DRILL_SLOT_MINUTES`` after the opening, to the second."""
        spent = self.exercise_time
        return None if spent is None else spent <= timedelta(minutes=DRILL_SLOT_MINUTES)


@dataclass(frozen=True, slots=True)
class Timeline:
    """When a participant was started, whether from a bundle, then each judgment in order."""

    login: str
    opened_at: datetime
    judgments: tuple[Judgment, ...]
    remote: bool = False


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
        journal: ResultStore,
        clock: Clock,
        work_root: Path,
    ) -> None:
        """Inject the local forge, its stores and the use cases of the GitHub flow.

        ``journal`` records who works from a bundle and the times they declared.
        """
        self._forge = forge
        self._vcs = vcs
        self._start = start
        self._evaluate = evaluate
        self._record = record
        self._store = store
        self._journal = journal
        self._clock = clock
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

    def bundle(self, exercise_id: str, login: str, dest: Path) -> Bundle:
        """Start ``login``, write their answer branch alone to ``dest`` and how to begin.

        The participant works on their own machine from then on, so the journal marks them:
        their times are the ones they declare, not the forge's. The instructions go next to
        the bundle, ``.md`` instead of ``.bundle``: they cannot sit inside it, since the
        participant must know before cloning that the clone starts the slot. They hold no
        part of the ticket. So does the script that writes the answer to send back, from the
        sources alone (``drill_answer``).

        Raises:
            ForgeError: Invalid login.
            ConfigError: No such exercise, or ``dest`` does not end in ``.bundle``.
        """
        if dest.suffix != ".bundle":
            raise ConfigError(f"the bundle must end in .bundle, got {dest.name}")
        exercise = self.exercise(exercise_id)
        started = self.start(exercise_id, login)
        self._forge.export_bundle(started.branch, dest)
        names = {
            "exercise_id": exercise_id,
            "login": login,
            "branch": started.branch,
            "base": f"origin/{started.branch}",
            "bundle_name": dest.name,
            "script_name": script_name(login),
            "zip_name": answer_name(login),
            "sources": exercise.environment.sources,
            "slot_minutes": DRILL_SLOT_MINUTES,
        }
        instructions = dest.with_suffix(".md")
        instructions.write_text(render("drill_bundle.md.j2", **names), encoding="utf-8")
        script = dest.with_name(script_name(login))
        script.write_text(render("drill_answer.sh.j2", **names), encoding="utf-8")
        issued = _BundleIssued(exercise_id=exercise_id, login=login, issued_at=self._clock.now())
        self._journal.append(issued.model_dump_json())
        return Bundle(started, dest, instructions, script)

    def submit(
        self,
        exercise_id: str,
        login: str,
        patch: str,
        identity: str,
        salt: bytes,
        declared: ParticipantClock | None = None,
        answer_sha256: str | None = None,
    ) -> Evaluation:
        """Judge ``patch``, a diff against the exercise branch, as the next attempt of ``login``.

        Each attempt replaces the previous one on the answer branch, as a new push would. A
        participant working from a bundle must come with ``declared``, the times they took on
        their own clock; one working on the forge must not.

        Raises:
            ConfigError: No such exercise, ``login`` has not started it, declared times are
                missing, unexpected or implausible, or the patch does not apply to the
                exercise branch.
            SecurityViolationError: The seal does not decrypt with ``identity``.
        """
        exercise = self.exercise(exercise_id)
        branch = answer_branch(exercise.id, login)
        start = self._forge.bot_commit(branch, start_subject(exercise.id, login))
        if start is None:
            raise ConfigError(f"{login} has not started {exercise.id}: run `ukemi drill start`")
        remote = login in self._remote(exercise.id)
        self._check_declared(login, declared, start.committed_at, remote=remote)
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
        if declared is not None:
            entry = _Declared(
                exercise_id=exercise.id,
                login=login,
                head_sha=pull.head_sha,
                opened_at=declared.opened_at,
                submitted_at=declared.submitted_at,
                answer_sha256=answer_sha256,
            )
            self._journal.append(entry.model_dump_json())
        return evaluation

    def submit_answer(
        self,
        exercise_id: str,
        answer: Answer,
        identity: str,
        salt: bytes,
        answer_sha256: str | None = None,
    ) -> Evaluation:
        """Judge an answer file as the next attempt of the participant it names.

        ``answer_sha256``, the digest of the file, is kept so that ``judged_answers`` knows it.

        Raises:
            ConfigError: The answer is for another exercise, or as ``submit``.
            SecurityViolationError: The seal does not decrypt with ``identity``.
        """
        if answer.exercise_id != exercise_id:
            raise ConfigError(
                f"this answer is for exercise {answer.exercise_id}, not {exercise_id}"
            )
        declared = ParticipantClock(answer.opened_at, answer.submitted_at)
        return self.submit(
            exercise_id, answer.login, answer.patch, identity, salt, declared, answer_sha256
        )

    def judged_answers(self, exercise_id: str) -> frozenset[str]:
        """The SHA-256 of every answer file already judged for ``exercise_id``."""
        return frozenset(
            entry.answer_sha256
            for entry in self._entries(exercise_id)
            if isinstance(entry, _Declared) and entry.answer_sha256 is not None
        )

    def _check_declared(
        self,
        login: str,
        declared: ParticipantClock | None,
        started: datetime,
        *,
        remote: bool,
    ) -> None:
        if not remote:
            if declared is not None:
                raise ConfigError(f"{login} works on the forge: their times are Ukemi's own")
            return
        if declared is None:
            raise ConfigError(
                f"{login} works from a bundle: give the times they declared, when they cloned "
                "it and when they wrote the patch"
            )
        if declared.submitted_at < declared.opened_at:
            raise ConfigError("the declared submission is before the declared opening")
        if declared.opened_at < started - CLOCK_TOLERANCE:
            raise ConfigError("the declared opening is before the bundle was made")
        if declared.submitted_at > self._clock.now() + CLOCK_TOLERANCE:
            raise ConfigError("the declared submission is in the future")

    def _entries(self, exercise_id: str) -> list[_BundleIssued | _Declared]:
        try:
            entries = [_ENTRY.validate_json(line) for line in self._journal.read_all()]
        except ValidationError as err:
            raise ConfigError(f"the drill journal is invalid: {err.error_count()} errors") from err
        return [entry for entry in entries if entry.exercise_id == exercise_id]

    def _remote(self, exercise_id: str) -> set[str]:
        return {e.login for e in self._entries(exercise_id) if isinstance(e, _BundleIssued)}

    def timelines(
        self, exercise_id: str, salt: bytes, exclude: Collection[str] = ()
    ) -> tuple[Timeline, ...]:
        """Every participant who opened ``exercise_id``, by login, except ``exclude``.

        On the forge, the opening is the start commit and each submission is timed by the
        judge (``judged_at``): the times come from the forge and the result store, not from a
        clock the participant controls. From a bundle they cannot, so each judgment carries
        the times the participant declared, matched by the commit judged.
        """
        entries = self._entries(exercise_id)
        remote = {e.login for e in entries if isinstance(e, _BundleIssued)}
        declared = {
            e.head_sha: ParticipantClock(e.opened_at, e.submitted_at)
            for e in entries
            if isinstance(e, _Declared)
        }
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
            judgments = tuple(
                Judgment(
                    r,
                    r.judged_at - start.committed_at,
                    remote=login in remote,
                    declared=declared.get(r.head_sha),
                )
                for r in mine
            )
            found.append(Timeline(login, start.committed_at, judgments, login in remote))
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
