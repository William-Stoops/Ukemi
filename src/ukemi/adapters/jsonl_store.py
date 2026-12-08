"""Result records as a JSON Lines file (the local stand-in for the ``results`` branch)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


class JsonlStore:
    """Append-only JSON Lines file."""

    def __init__(self, path: Path) -> None:
        """Use ``path``; it is created on first append."""
        self._path = path

    def append(self, line: str) -> None:
        """Append one record; it must be a single line."""
        if "\n" in line or "\r" in line:
            raise ValueError("a record must fit on one line")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def read_all(self) -> tuple[str, ...]:
        """Every stored line, oldest first; nothing if the file does not exist."""
        if not self._path.exists():
            return ()
        text = self._path.read_text(encoding="utf-8")
        return tuple(line for line in text.splitlines() if line.strip())
