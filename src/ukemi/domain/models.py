"""Immutable value objects of the domain (spec 5.3).

Every value is a frozen, slotted dataclass whose collections are tuples or frozensets.
Paths are POSIX strings relative to the repository root: the domain never touches a file system.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class ExerciseType(StrEnum):
    """Kind of exercise (spec 3.1)."""

    CHANGE_REQUEST = "change_request"
    INJECTED_BUG = "injected_bug"


class Difficulty(StrEnum):
    """Difficulty derived from the size of the reference change (spec 7.2)."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class TestOutcome(StrEnum):
    """Outcome of one test in one run."""

    __test__ = False  # not a pytest test class, despite the name

    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"


class VerdictOutcome(StrEnum):
    """Outcome of a judged attempt (spec 8.5)."""

    PASSED = "passed"
    PARTIAL = "partial"
    FAILED = "failed"
    NOT_JUDGED = "not_judged"


class VerdictReason(StrEnum):
    """Why a verdict is what it is, when the counts alone do not say it."""

    TIMEOUT = "timeout"
    OUTPUT_TOO_LARGE = "output_too_large"
    DRAFT = "draft"
    FORBIDDEN_FILE = "forbidden_file"
    SUSPICIOUS_CODE = "suspicious_code"
    NO_START_COMMIT = "no_start_commit"
    EXERCISE_ARCHIVED = "exercise_archived"
    NO_ATTEMPTS_LEFT = "no_attempts_left"
    INFRASTRUCTURE_ERROR = "infrastructure_error"


class VerdictFlag(StrEnum):
    """Extra facts attached to a verdict."""

    UNSTABLE = "unstable"


class ChangeStatus(StrEnum):
    """Status of a path in a submission, as reported by ``git diff --raw``."""

    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"


@dataclass(frozen=True, slots=True)
class RepoSnapshot:
    """The state of the product repository a run works on."""

    repository: str
    commit: str
    committed_at: datetime
    python: str


@dataclass(frozen=True, slots=True)
class TestRunResult:
    """Parsed result of one test run.

    Attributes:
        outcomes: Pairs of (test id, outcome), sorted by test id.
        duration_s: Wall-clock duration of the run in seconds.
        timed_out: True when the run hit its hard time limit.
        output_too_large: True when the JUnit report exceeded its size cap.
    """

    __test__ = False  # not a pytest test class, despite the name

    outcomes: tuple[tuple[str, TestOutcome], ...]
    duration_s: float
    timed_out: bool = False
    output_too_large: bool = False

    def as_dict(self) -> dict[str, TestOutcome]:
        """Return the outcomes as a new dictionary keyed by test id."""
        return dict(self.outcomes)

    def ids_with(self, outcome: TestOutcome) -> frozenset[str]:
        """Return the ids of the tests that ended with ``outcome``."""
        return frozenset(test_id for test_id, value in self.outcomes if value is outcome)


@dataclass(frozen=True, slots=True)
class TestInventory:
    """What two full runs of the suite say about it (spec 7.1, step 2).

    Attributes:
        test_ids: Every test id seen, sorted.
        duration_s: Duration of the first run.
        flaky: Tests whose outcome differed between the two runs; excluded everywhere.
        failing: Tests that failed in both runs (a red suite).
    """

    __test__ = False  # not a pytest test class, despite the name

    test_ids: tuple[str, ...]
    duration_s: float
    flaky: frozenset[str]
    failing: frozenset[str]

    @property
    def stable_ids(self) -> frozenset[str]:
        """Tests usable by later steps: seen, not flaky, not failing."""
        return frozenset(self.test_ids) - self.flaky - self.failing


@dataclass(frozen=True, slots=True)
class CommitRecord:
    """One commit of the product history, reduced to what profiling needs."""

    sha: str
    committed_at: datetime
    co_authors: tuple[str, ...]
    paths: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ModuleFacts:
    """Measured facts about one source module (spec 7.1, step 5)."""

    path: str
    lines: int
    coverage: float
    covering_tests: frozenset[str]
    fan_in: int
    churn_90d: int
    agent_share: float
    human_touch_30d: bool
    critical: bool


@dataclass(frozen=True, slots=True)
class ModuleProfile:
    """Facts plus the eligibility decision and the selection score."""

    facts: ModuleFacts
    eligible: bool
    ineligibility_reasons: tuple[str, ...]
    score: float

    @property
    def path(self) -> str:
        """Repository-relative path of the module."""
        return self.facts.path


@dataclass(frozen=True, slots=True)
class HiddenSuite:
    """The tests a participant never sees (spec 5.3).

    Attributes:
        files: Pairs of (repository-relative path, file content) restored at judging time.
        test_ids: Every hidden test id; the denominator of the verdict.
        fail_to_pass: Hidden tests that fail before the reference change and pass after it.
        pass_to_pass: Existing tests that pass on the exercise branch; breaking one is a
            regression.
    """

    files: tuple[tuple[str, str], ...]
    test_ids: tuple[str, ...]
    fail_to_pass: tuple[str, ...]
    pass_to_pass: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReferenceChange:
    """The generator's own solution."""

    diff: str
    files_touched: tuple[str, ...]
    lines_changed: int


@dataclass(frozen=True, slots=True)
class ExerciseSpec:
    """Public part of an exercise."""

    id: str
    type: ExerciseType
    module: str
    title: str
    ticket: str
    difficulty: Difficulty
    target_minutes: int
    max_attempts: int


@dataclass(frozen=True, slots=True)
class ChangedPath:
    """One path changed by a submission.

    Attributes:
        path: Repository-relative POSIX path.
        status: Added, modified or deleted.
        mode: Git file mode of the new version (``000000`` for a deletion).
    """

    path: str
    status: ChangeStatus
    mode: str


@dataclass(frozen=True, slots=True)
class Verdict:
    """Objective result of one judged attempt (spec 8.5)."""

    outcome: VerdictOutcome
    hidden_passed: int
    hidden_total: int
    regressions: int
    reason: VerdictReason | None = None
    flags: frozenset[VerdictFlag] = field(default_factory=frozenset)
