"""Common base of every file format: strict, frozen, unknown keys rejected (spec 11)."""

from __future__ import annotations

from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, StringConstraints

MAX_COUNT: Final = 10_000
MAX_DURATION_MIN: Final = 10_080

ExerciseId = Annotated[str, StringConstraints(pattern=r"^\d{4}-W\d{2}-[0-9a-f]{4}$")]
Sha = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{7,64}$")]
Pseudonym = Annotated[str, StringConstraints(pattern=r"^hmac:[0-9a-f]{16}$")]
RelativePath = Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class Contract(BaseModel):
    """Base model of every format that crosses a boundary."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    def to_json(self) -> str:
        """Serialize deterministically: field order of the model, two-space indent, newline."""
        return self.model_dump_json(indent=2) + "\n"

    def to_line(self) -> str:
        """Serialize on one line, for JSON Lines files."""
        return self.model_dump_json()
