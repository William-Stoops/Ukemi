"""Version control: history, blame, tree export and submissions read as data."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping
    from datetime import datetime
    from pathlib import Path

    from ukemi.domain.models import ChangedPath, CommitRecord


@dataclass(frozen=True, slots=True)
class HeadInfo:
    """The commit a run works on."""

    sha: str
    committed_at: datetime


class Vcs(Protocol):
    """Read-only access to a git repository (a working copy or a bare repository)."""

    def head(self, repo: Path, ref: str = "HEAD") -> HeadInfo:
        """Resolve ``ref`` to a commit."""
        ...

    def export_tree(self, repo: Path, commit: str, dest: Path) -> None:
        """Write the tracked files of ``commit`` into the empty directory ``dest``."""
        ...

    def history(self, repo: Path, commit: str, since: datetime) -> tuple[CommitRecord, ...]:
        """Commits reachable from ``commit`` and committed after ``since``, with their paths."""
        ...

    def blame(self, repo: Path, commit: str, path: str) -> tuple[str, ...]:
        """For each line of ``path`` at ``commit``, the sha of the commit that last changed it."""
        ...

    def co_authors(self, repo: Path, shas: Collection[str]) -> Mapping[str, tuple[str, ...]]:
        """The ``Co-authored-by`` trailer values of each commit."""
        ...

    def changed_paths(self, repo: Path, base: str, head: str) -> tuple[ChangedPath, ...]:
        """Paths that differ between two commits, renames split into delete plus add."""
        ...

    def read_file(self, repo: Path, commit: str, path: str) -> bytes | None:
        """Content of ``path`` at ``commit`` (never checked out), or None if absent."""
        ...

    def origin_slug(self, repo: Path) -> str | None:
        """``owner/name`` of the ``origin`` remote when it is a GitHub URL."""
        ...

    def apply_patch(self, tree: Path, patch: str) -> None:
        """Apply a unified diff to a plain directory."""
        ...
