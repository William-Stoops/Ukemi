"""Running the product's pytest suite on the runner (analysis and mutation screening)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from ukemi.domain.models import TestRunResult


@dataclass(frozen=True, slots=True)
class PreparedEnvironment:
    """A virtual environment with the project and its test dependencies installed.

    Attributes:
        root: Directory of the virtual environment.
        python_version: Full version of its interpreter, for example ``3.12.8``.
        packages: ``pip freeze`` lines, sorted.
    """

    root: Path
    python_version: str
    packages: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FileCoverage:
    """Coverage of one source file.

    Attributes:
        statements: Number of executable statements.
        executed: Lines executed by anything (tests or import time).
        contexts: For each executed line, the test ids that executed it.
    """

    statements: int
    executed: frozenset[int]
    contexts: Mapping[int, frozenset[str]]


@dataclass(frozen=True, slots=True)
class CoverageRun:
    """A test run plus per-test line coverage keyed by repository-relative path."""

    result: TestRunResult
    files: Mapping[str, FileCoverage]


@dataclass(frozen=True, slots=True)
class PytestRequest:
    """What to run.

    Attributes:
        args: Arguments taken from ``tests.command`` (after ``pytest``), then the test paths.
        selection: Node ids to run instead of the test paths; None runs ``args`` as is.
        timeout_s: Hard limit for the whole run.
    """

    args: tuple[str, ...]
    timeout_s: float
    selection: tuple[str, ...] | None = None


class TestEnvironmentFactory(Protocol):
    """Builds the virtual environment the product's tests run in."""

    def prepare(self, tree: Path, python: str, install: Sequence[str]) -> PreparedEnvironment:
        """Create a fresh virtual environment and run the install command in ``tree``."""
        ...


class TestRunner(Protocol):
    """Runs pytest in a prepared environment and parses its JUnit report."""

    def run(self, tree: Path, env: PreparedEnvironment, request: PytestRequest) -> TestRunResult:
        """Run the suite (or a selection) once."""
        ...

    def run_with_coverage(
        self, tree: Path, env: PreparedEnvironment, request: PytestRequest, sources: Sequence[str]
    ) -> CoverageRun:
        """Run the suite once with per-test coverage contexts on ``sources``."""
        ...
