"""Output models of the prompts (spec 9.3). The AI's answer must validate against them.

Constraints that provider-side schemas do not support (lengths, bounds) are still enforced here
by pydantic after parsing.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ukemi.domain.change_request import parse_problem, strip_code_fence


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ChangeIdea(_Answer):
    """One change a tech lead could plausibly ask for."""

    title: str = Field(min_length=5, max_length=120)
    motivation: str = Field(min_length=10, max_length=1500)
    expected_behaviour: str = Field(min_length=10, max_length=3000)
    entry_points: list[str] = Field(min_length=1, max_length=10)
    estimated_lines: int = Field(ge=0, le=1000)
    needs_new_dependency: bool
    needs_network: bool
    needs_file_io: bool
    realism_note: str = Field(max_length=1000)


class ProposedChanges(_Answer):
    """P1: five distinct ideas."""

    ideas: list[ChangeIdea] = Field(min_length=5, max_length=5)


class HiddenTestFile(_Answer):
    """One pytest file under tests/_ukemi/; it must parse once any wrapping fence is removed."""

    path: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=40_000)

    @field_validator("content")
    @classmethod
    def _parses_once_unfenced(cls, content: str) -> str:
        # The fence goes first: a fenced file is fixed silently (Q-27) and must not spend the
        # single repair call that a real syntax error gets (Q-29). C2 still checks again.
        clean = strip_code_fence(content)
        problem = parse_problem(clean)
        if problem is not None:
            raise ValueError(f"the file does not parse ({problem})")
        return clean


class HiddenTests(_Answer):
    """P2: hidden test files and the tests that must fail before the change."""

    files: list[HiddenTestFile] = Field(min_length=1, max_length=3)
    fail_to_pass: list[str] = Field(min_length=3, max_length=50)


class SourceEdit(_Answer):
    """Replace one exact, unique snippet of a source file (empty ``old_text`` creates a file)."""

    path: str = Field(min_length=1, max_length=200)
    old_text: str = Field(max_length=20_000)
    new_text: str = Field(max_length=20_000)


class ReferenceEdits(_Answer):
    """P3: the reference change as exact edits; Ukemi turns them into a unified diff."""

    edits: list[SourceEdit] = Field(min_length=1, max_length=20)


class Ticket(_Answer):
    """P4: the ticket a participant reads."""

    title: str = Field(min_length=5, max_length=120)
    body: str = Field(min_length=50, max_length=6_000)


class Debrief(_Answer):
    """P5: what the reference change does and why, posted when the exercise closes."""

    body: str = Field(min_length=50, max_length=8_000)


class _Rubric(_Answer):
    """The criteria R1 to R6 of spec 9.4, scored from 1 (bad) to 3 (good)."""

    r1_complete_specification: int = Field(ge=1, le=3)
    r2_not_too_narrow: int = Field(ge=1, le=3)
    r3_not_too_wide: int = Field(ge=1, le=3)
    r4_realism: int = Field(ge=1, le=3)
    r5_size: int = Field(ge=1, le=3)
    r6_no_leak: int = Field(ge=1, le=3)

    def scores(self) -> dict[str, int]:
        """Scores keyed by criterion, as stored in the seal."""
        return {
            "R1": self.r1_complete_specification,
            "R2": self.r2_not_too_narrow,
            "R3": self.r3_not_too_wide,
            "R4": self.r4_realism,
            "R5": self.r5_size,
            "R6": self.r6_no_leak,
        }


class Review(_Rubric):
    """P6 v1: scores R1 to R6, a verdict and short reasons (spec 9.4)."""

    verdict: Literal["accept", "reject"]
    reasons: list[str] = Field(max_length=10)


class ReviewV2(_Rubric):
    """P6 v2: R7 too, the ticket gives away neither where nor how to change the code (Q-34).

    The verdict comes after every score, as in v1, so the model scores before it decides.
    """

    r7_no_hint: int = Field(ge=1, le=3)
    verdict: Literal["accept", "reject"]
    reasons: list[str] = Field(max_length=10)

    def scores(self) -> dict[str, int]:
        """Scores keyed R1 to R7, as stored in the seal."""
        return {**super().scores(), "R7": self.r7_no_hint}
