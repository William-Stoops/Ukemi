"""Output models of the prompts (spec 9.3). The AI's answer must validate against them.

Constraints that provider-side schemas do not support (lengths, bounds) are still enforced here
by pydantic after parsing.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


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
    """One pytest file under tests/_ukemi/."""

    path: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=40_000)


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
