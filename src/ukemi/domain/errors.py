"""Exception hierarchy shared by every layer (spec 5.6).

Adapters translate third-party exceptions into these types at the port boundary, so nothing
from subprocess, httpx or pyrage leaks upward. The CLI maps each type to an exit code.
"""

from __future__ import annotations


class UkemiError(Exception):
    """Base class of every error Ukemi raises on purpose."""


class ConfigError(UkemiError):
    """The configuration or a prerequisite is wrong; the admin must fix it (exit code 2)."""


class NotEligibleError(UkemiError):
    """The repository or module cannot host an exercise right now (exit code 1)."""


class GenerationFailedError(UkemiError):
    """No candidate exercise survived a stage of the generation pipeline (exit code 1)."""

    def __init__(self, stage: str, reason: str) -> None:
        """Record which stage stopped the run and why.

        Args:
            stage: Name of the pipeline stage, as written in the run report.
            reason: Human-readable explanation, free of code and test content.
        """
        super().__init__(f"{stage}: {reason}")
        self.stage = stage
        self.reason = reason


class CheckFailedError(UkemiError):
    """A validation check (C1 to C11) rejected a candidate."""

    def __init__(self, check: str, detail: str) -> None:
        """Record the failed check.

        Args:
            check: Check identifier, for example ``C3``.
            detail: Explanation, free of code and test content.
        """
        super().__init__(f"{check}: {detail}")
        self.check = check
        self.detail = detail


class BudgetExceededError(UkemiError):
    """The AI budget of the run is spent (exit code 1)."""


class ProviderError(UkemiError):
    """The AI provider failed."""

    def __init__(
        self, message: str, *, retryable: bool, cost_eur: float = 0.0, repair_calls: int = 0
    ) -> None:
        """Record whether a retry could help and what the failed attempt cost.

        Args:
            message: Explanation of the failure, free of prompt and completion content.
            retryable: True for timeouts, HTTP 429 and 5xx.
            cost_eur: Money already spent by the failed call (an answer that did not
                validate is still billed), so the budget stays exact.
            repair_calls: Repair calls spent before the failure (0 or 1, spec 9.2), counted in
                the run report.
        """
        super().__init__(message)
        self.retryable = retryable
        self.cost_eur = cost_eur
        self.repair_calls = repair_calls


class ForgeError(UkemiError):
    """The forge (GitHub or the local forge) refused or failed an operation."""


class SandboxError(UkemiError):
    """The sandbox could not be prepared or run (an infrastructure error, not a verdict)."""


class VcsError(UkemiError):
    """A git operation failed."""


class TestRunError(UkemiError):
    """The test runner could not run the suite (environment broken, not a test failure)."""

    __test__ = False  # not a pytest test class, despite the name


class SecurityViolationError(UkemiError):
    """A security rule was broken: forbidden content, path escape, public repository (exit 3)."""
