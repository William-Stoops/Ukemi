"""Secret detection before anything leaves the client's repository (SEC-08, SEC-09)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True, slots=True, order=True)
class SecretFinding:
    """Where a secret was found: never the secret itself.

    Attributes:
        path: Path relative to the scanned root (empty when scanning text).
        line: First line of the finding.
        rule: Identifier of the detection rule.
    """

    path: str
    line: int
    rule: str


class SecretScanner(Protocol):
    """Finds secrets in files and text."""

    def scan_tree(self, root: Path) -> tuple[SecretFinding, ...]:
        """Scan every file under ``root``."""
        ...

    def scan_text(self, text: str) -> tuple[SecretFinding, ...]:
        """Scan a text, for example a context pack before an AI call."""
        ...
