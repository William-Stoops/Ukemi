"""The locked-down place where every untrusted line of code runs (spec 10.4, SEC-02, SEC-07)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from ukemi.domain.models import TestRunResult


@dataclass(frozen=True, slots=True)
class SandboxEnvironment:
    """A virtual environment built inside the sandbox image from a trusted tree.

    Attributes:
        root: Host directory holding the virtual environment (mounted read-only when tests run).
        image: Image reference, pinned by digest.
    """

    root: Path
    image: str


class Sandbox(Protocol):
    """Runs pytest on an evaluation tree with no network, no secrets and hard limits."""

    def prepare(self, tree: Path, install: Sequence[str]) -> SandboxEnvironment:
        """Build the virtual environment from ``tree`` (with network; trusted code only)."""
        ...

    def run_pytest(
        self,
        tree: Path,
        env: SandboxEnvironment,
        args: Sequence[str],
        timeout_s: float,
    ) -> TestRunResult:
        """Run pytest on ``tree`` and return the parsed JUnit report; output is discarded."""
        ...
