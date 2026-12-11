"""``run-report.json``: per-run stages, durations, costs and reasons (spec 11.5).

It never contains code, prompts, completions, hidden-test names or ticket text.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import Field

from ukemi.contracts._base import Contract, ExerciseId


class StageStatus(StrEnum):
    """How a stage ended."""

    OK = "ok"
    REJECTED = "rejected"
    FAILED = "failed"
    SKIPPED = "skipped"


class RunOutcome(StrEnum):
    """How the whole run ended."""

    PUBLISHED = "published"
    VALIDATED = "validated"
    NOTHING_PUBLISHED = "nothing_published"


class StageReport(Contract):
    """One stage of the pipeline."""

    name: str
    status: StageStatus
    duration_s: float = Field(ge=0)
    cost_eur: float = Field(ge=0, default=0.0)
    repair_calls: int = Field(ge=0, default=0)
    candidate: int | None = None
    check: str | None = None
    reason: str | None = Field(default=None, max_length=500)


class RunEnvironment(Contract):
    """Python version and installed packages of the analysis environment (spec 7.1, step 1).

    Not in spec 11.5 v0.2, which asks for them in prose (see docs/spec-questions.md, Q-03).
    """

    python: str
    packages: tuple[str, ...]


class RunAi(Contract):
    """The AI of a run: what the configuration named and which models actually answered."""

    provider: str
    model: str
    models_used: tuple[str, ...]
    catalog_version: str


class RunReport(Contract):
    """Root of ``run-report.json``."""

    version: Literal[1] = 1
    run_id: str
    outcome: RunOutcome
    exercise_id: ExerciseId | None
    stages: tuple[StageReport, ...]
    candidates_tried: int = Field(ge=0)
    total_cost_eur: float = Field(ge=0)
    environment: RunEnvironment | None = None
    ai: RunAi | None = None
