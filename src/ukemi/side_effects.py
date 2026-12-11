"""The catalogue of libraries that reach outside the code, shipped with Ukemi.

An area that imports one of them touches the outside: a payment service, a database, a queue
or another service (knowledge-model.md, 12.8). The catalogue is data, read once and checked:
each category has a unique identifier, a label and import names, and no import name belongs
to two categories.
"""

from __future__ import annotations

from functools import cache
from importlib import resources
from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

SIDE_EFFECTS_FILE: Final = "side_effects.json"

ImportName = Annotated[
    str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
]


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Category(_Entry):
    """A kind of outside service, and the import names that reach it."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(min_length=1)
    imports: tuple[ImportName, ...] = Field(min_length=1)


class SideEffects(_Entry):
    """``side_effects.json``, in the catalogue's order, which the map's grouping follows."""

    version: Literal[1]
    categories: tuple[Category, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _each_name_once(self) -> Self:
        ids = [category.id for category in self.categories]
        if len(ids) != len(set(ids)):
            raise ValueError("a category identifier is used twice")
        names = [name for category in self.categories for name in category.imports]
        if len(names) != len(set(names)):
            raise ValueError("an import name belongs to two categories")
        return self


@cache
def side_effects() -> SideEffects:
    """The catalogue shipped with this release."""
    raw = resources.files("ukemi").joinpath(SIDE_EFFECTS_FILE).read_text(encoding="utf-8")
    return SideEffects.model_validate_json(raw)
