"""Append-only storage of result records (spec 11.4)."""

from __future__ import annotations

from typing import Protocol


class ResultStore(Protocol):
    """Stores one JSON object per line."""

    def append(self, line: str) -> None:
        """Append one serialized record (a single line of JSON)."""
        ...

    def read_all(self) -> tuple[str, ...]:
        """Return every stored line, oldest first."""
        ...
