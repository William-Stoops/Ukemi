"""The tools Ukemi needs on the host: checked by ``ukemi init`` before the first run."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ToolStatus:
    """Whether one tool is ready, with its version or what to do."""

    name: str
    ready: bool
    detail: str


class HostTools(Protocol):
    """Checks the host's tools without changing anything."""

    def check(self) -> tuple[ToolStatus, ...]:
        """One status per tool, in the order they are needed."""
        ...
