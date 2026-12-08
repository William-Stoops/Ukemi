"""``analysis.json``: output of ``ukemi analyze`` (spec 11.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from ukemi.contracts._base import Contract, RelativePath


class SuiteSummary(Contract):
    """What the two full runs said about the suite."""

    tests: int = Field(ge=0)
    duration_s: float = Field(ge=0)
    flaky: tuple[str, ...]


class ModuleEntry(Contract):
    """Profile of one source module."""

    path: RelativePath
    lines: int = Field(ge=0)
    coverage: float = Field(ge=0, le=1)
    covering_tests: int = Field(ge=0)
    fan_in: int = Field(ge=0)
    churn_90d: int = Field(ge=0)
    agent_share: float = Field(ge=0, le=1)
    human_touch_30d: bool
    critical: bool
    eligible: bool
    ineligibility_reasons: tuple[str, ...]
    score: float = Field(ge=0)


class Draw(Contract):
    """The seeded draw of the module of the week; ``module`` is None if nothing is eligible."""

    seed: str
    module: RelativePath | None


class AnalysisFile(Contract):
    """Root of ``analysis.json``."""

    version: Literal[1] = 1
    repository: str
    commit: str
    created_at: datetime
    python: str
    suite: SuiteSummary
    modules: tuple[ModuleEntry, ...]
    draw: Draw
