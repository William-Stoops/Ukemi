"""``.ukemi/exercise.json``: the public description of an exercise (spec 11.2)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from ukemi.contracts._base import Contract, ExerciseId, RelativePath
from ukemi.domain.models import Difficulty, ExerciseType


class ExerciseEnvironment(Contract):
    """How the judge rebuilds the environment from the exercise tree alone.

    Not in spec 11.2 v0.2: the judge needs these values and the copy carries no ``.ukemi.yml``
    (see docs/spec-questions.md, Q-05).
    """

    python: str
    install: str
    sources: tuple[RelativePath, ...]
    test_paths: tuple[RelativePath, ...]
    test_timeout_minutes: int = Field(ge=1, le=60)


class ExerciseFile(Contract):
    """Root of ``exercise.json``."""

    version: Literal[1] = 1
    id: ExerciseId
    type: ExerciseType
    module: RelativePath
    title: str = Field(min_length=1, max_length=200)
    difficulty: Difficulty
    target_minutes: int = Field(ge=1, le=480)
    max_attempts: int = Field(ge=1, le=10)
    opens_at: datetime
    closes_at: datetime
    branch: str
    test_command: str
    tool_version: str
    environment: ExerciseEnvironment
