"""Result records, one JSON object per line in ``results.jsonl`` (spec 11.4).

The evaluate job outputs a ``ResultRecord``; the record job validates it again (it was derived
from participant-influenced output) and appends it.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter

from ukemi.contracts._base import (
    MAX_COUNT,
    MAX_DURATION_MIN,
    Contract,
    ExerciseId,
    Pseudonym,
    RelativePath,
    Sha,
)
from ukemi.domain.models import (
    Difficulty,
    ExerciseType,
    VerdictFlag,
    VerdictOutcome,
    VerdictReason,
)

Count = Annotated[int, Field(ge=0, le=MAX_COUNT)]


class DisputeReason(StrEnum):
    """The only reasons a participant can give for a dispute (spec 8.6)."""

    TESTS_TOO_NARROW = "tests_too_narrow"
    TESTS_TOO_WIDE = "tests_too_wide"
    TICKET_UNCLEAR = "ticket_unclear"
    ENVIRONMENT = "environment"
    OTHER = "other"


class ResultRecord(Contract):
    """One judged (or not judged) attempt.

    ``reason`` is not in spec 11.4 v0.2: it says why an attempt was not judged or failed
    without counts (timeout, output too large). It is an enum, never free text.
    """

    version: Literal[1] = 1
    kind: Literal["result"] = "result"
    exercise_id: ExerciseId
    module: RelativePath
    type: ExerciseType
    difficulty: Difficulty
    participant: Pseudonym
    attempt: int = Field(ge=1, le=10)
    head_sha: Sha
    outcome: VerdictOutcome
    reason: VerdictReason | None = None
    hidden_passed: Count
    hidden_total: Count
    regressions: Count
    duration_min: int = Field(ge=0, le=MAX_DURATION_MIN)
    flags: tuple[VerdictFlag, ...] = ()
    judged_at: datetime


class DisputeRecord(Contract):
    """A participant contests a verdict."""

    version: Literal[1] = 1
    kind: Literal["dispute"] = "dispute"
    exercise_id: ExerciseId
    participant: Pseudonym
    attempt: int = Field(ge=1, le=10)
    reason_code: DisputeReason
    opened_at: datetime


class ResolutionRecord(Contract):
    """An admin resolves a dispute."""

    version: Literal[1] = 1
    kind: Literal["resolution"] = "resolution"
    exercise_id: ExerciseId
    participant: Pseudonym
    attempt: int = Field(ge=1, le=10)
    decision: Literal["upheld", "overturned"]
    resolved_at: datetime


class TombstoneRecord(Contract):
    """Erasure: every record with this pseudonym is ignored, then removed at compaction."""

    version: Literal[1] = 1
    kind: Literal["tombstone"] = "tombstone"
    participant: Pseudonym
    created_at: datetime


Record = Annotated[
    ResultRecord | DisputeRecord | ResolutionRecord | TombstoneRecord,
    Field(discriminator="kind"),
]

RECORD_ADAPTER: TypeAdapter[Record] = TypeAdapter(Record)


def parse_record(line: str) -> Record:
    """Parse and validate one line of ``results.jsonl``.

    Raises:
        pydantic.ValidationError: The line is not a valid record of a known version.
    """
    return RECORD_ADAPTER.validate_json(line, strict=True)
