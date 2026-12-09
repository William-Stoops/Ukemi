"""Seal contents, age-encrypted in ``.ukemi/seal.age`` (spec 11.3)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from ukemi.contracts._base import Contract, ExerciseId, RelativePath


class GenerationInfo(Contract):
    """How the exercise was generated; enough to regenerate it.

    ``provider``, ``model``, ``review_scores`` and ``blind_solve`` are None when no AI was used
    (injected bugs in milestone M0). ``blind_solve`` is the verdict of P7 (``passed``,
    ``partial`` or ``failed``), ``skipped`` when P7 is off, or ``error`` when the provider
    failed it.
    """

    provider: str | None
    model: str | None
    prompt_versions: dict[str, int]
    seed: str
    cost_eur: float = Field(ge=0)
    review_scores: dict[str, int] | None
    blind_solve: str | None


class SealContents(Contract):
    """Everything the participant must not see before the exercise closes.

    ``hidden_test_ids`` and ``pass_to_pass`` are not in spec 11.3 v0.2; the judge needs them to
    count hidden tests and regressions (see docs/spec-questions.md, Q-04).
    """

    version: Literal[1] = 1
    exercise_id: ExerciseId
    hidden_tests: dict[RelativePath, str]
    hidden_test_ids: tuple[str, ...] = Field(min_length=1)
    fail_to_pass: tuple[str, ...] = Field(min_length=1)
    pass_to_pass: tuple[str, ...]
    reference_diff: str
    debrief: str
    existing_test_fingerprints: dict[RelativePath, str]
    generation: GenerationInfo
