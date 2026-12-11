"""Builds ``run-report.json`` as a run progresses (spec 5.5, 11.5)."""

from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ukemi.contracts.run_report import (
    RunAi,
    RunEnvironment,
    RunOutcome,
    RunReport,
    StageReport,
    StageStatus,
)
from ukemi.domain.errors import CheckFailedError, UkemiError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator


@dataclass(slots=True)
class StageNote:
    """What a successful stage adds to its line of the report: counts only, never content."""

    reason: str | None = None


class RunReportBuilder:
    """Accumulates stage reports; never stores code, prompts, test names or ticket text."""

    def __init__(self, run_id: str) -> None:
        """Start an empty report for ``run_id``."""
        self._run_id = run_id
        self._stages: list[StageReport] = []
        self._candidates = 0
        self._environment: RunEnvironment | None = None
        self._ai: RunAi | None = None

    def add(
        self,
        name: str,
        status: StageStatus,
        duration_s: float,
        *,
        candidate: int | None = None,
        check: str | None = None,
        reason: str | None = None,
        cost_eur: float = 0.0,
        repair_calls: int = 0,
    ) -> None:
        """Append one stage."""
        self._stages.append(
            StageReport(
                name=name,
                status=status,
                duration_s=round(duration_s, 3),
                cost_eur=round(max(0.0, cost_eur), 6),
                repair_calls=max(0, repair_calls),
                candidate=candidate,
                check=check,
                reason=reason[:500] if reason else None,
            )
        )

    @contextmanager
    def stage(
        self,
        name: str,
        candidate: int | None = None,
        spent: Callable[[], float] | None = None,
        repairs: Callable[[], int] | None = None,
    ) -> Iterator[StageNote]:
        """Time a stage; a ``UkemiError`` is recorded as rejected or failed, then re-raised.

        The stage gets a ``StageNote``: what it writes there becomes the reason of its line
        when it succeeds, for example the verdict of the blind solve.

        Args:
            name: Stage name.
            candidate: Candidate number, for stages of the candidate loop.
            spent: Reads the money spent so far; the stage records what it added (H7).
            repairs: Reads the repair calls made so far; the stage records how many it added,
                so the bench tells first-answer yield from yield after repair (Q-29).
        """
        started = time.monotonic()
        spent_before = spent() if spent else 0.0
        repairs_before = repairs() if repairs else 0

        def cost() -> float:
            return spent() - spent_before if spent else 0.0

        def repaired() -> int:
            return repairs() - repairs_before if repairs else 0

        note = StageNote()
        try:
            yield note
        except CheckFailedError as err:
            self.add(
                name,
                StageStatus.REJECTED,
                time.monotonic() - started,
                candidate=candidate,
                check=err.check,
                reason=err.detail,
                cost_eur=cost(),
                repair_calls=repaired(),
            )
            raise
        except UkemiError as err:
            self.add(
                name,
                StageStatus.FAILED,
                time.monotonic() - started,
                candidate=candidate,
                reason=str(err),
                cost_eur=cost(),
                repair_calls=repaired(),
            )
            raise
        self.add(
            name,
            StageStatus.OK,
            time.monotonic() - started,
            candidate=candidate,
            reason=note.reason,
            cost_eur=cost(),
            repair_calls=repaired(),
        )

    def count_candidate(self) -> int:
        """Register one more candidate and return its 1-based number."""
        self._candidates += 1
        return self._candidates

    def set_ai(self, ai: RunAi) -> None:
        """Record the provider, the model called and the models that actually answered."""
        self._ai = ai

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
            ai=self._ai,
        )
