"""Builds ``run-report.json`` as a run progresses (spec 5.5, 11.5)."""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import TYPE_CHECKING

from ukemi.contracts.run_report import (
    RunEnvironment,
    RunOutcome,
    RunReport,
    StageReport,
    StageStatus,
)
from ukemi.domain.errors import CheckFailedError, UkemiError

if TYPE_CHECKING:
    from collections.abc import Iterator


class RunReportBuilder:
    """Accumulates stage reports; never stores code, prompts, test names or ticket text."""

    def __init__(self, run_id: str) -> None:
        """Start an empty report for ``run_id``."""
        self._run_id = run_id
        self._stages: list[StageReport] = []
        self._candidates = 0
        self._environment: RunEnvironment | None = None

    def add(
        self,
        name: str,
        status: StageStatus,
        duration_s: float,
        *,
        candidate: int | None = None,
        check: str | None = None,
        reason: str | None = None,
    ) -> None:
        """Append one stage."""
        self._stages.append(
            StageReport(
                name=name,
                status=status,
                duration_s=round(duration_s, 3),
                candidate=candidate,
                check=check,
                reason=reason[:500] if reason else None,
            )
        )

    @contextmanager
    def stage(self, name: str, candidate: int | None = None) -> Iterator[None]:
        """Time a stage; a ``UkemiError`` is recorded as rejected or failed, then re-raised."""
        started = time.monotonic()
        try:
            yield
        except CheckFailedError as err:
            self.add(
                name,
                StageStatus.REJECTED,
                time.monotonic() - started,
                candidate=candidate,
                check=err.check,
                reason=err.detail,
            )
            raise
        except UkemiError as err:
            self.add(
                name,
                StageStatus.FAILED,
                time.monotonic() - started,
                candidate=candidate,
                reason=str(err),
            )
            raise
        self.add(name, StageStatus.OK, time.monotonic() - started, candidate=candidate)

    def count_candidate(self) -> int:
        """Register one more candidate and return its 1-based number."""
        self._candidates += 1
        return self._candidates

    def set_environment(self, python: str, packages: tuple[str, ...]) -> None:
        """Record the analysis environment (spec 7.1, step 1)."""
        self._environment = RunEnvironment(python=python, packages=packages)

    def build(self, outcome: RunOutcome, exercise_id: str | None) -> RunReport:
        """Freeze the report."""
        return RunReport(
            run_id=self._run_id,
            outcome=outcome,
            exercise_id=exercise_id,
            stages=tuple(self._stages),
            candidates_tried=self._candidates,
            total_cost_eur=round(sum(stage.cost_eur for stage in self._stages), 4),
            environment=self._environment,
        )
