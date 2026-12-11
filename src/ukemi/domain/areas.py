"""The areas of a repository, groups of modules a CTO reads by (knowledge-model.md, 12.1)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DeclaredArea:
    """An area as `.ukemi.yml` declares it: a name and the globs of its modules."""

    name: str
    paths: tuple[str, ...]
