"""The history of a repository as the knowledge model reads it: who changed what, and when."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pathlib import Path

    from ukemi.domain.authorship import AuthoredCommit


class History(Protocol):
    """Read-only access to the authorship history of a git repository."""

    def commits(self, repo: Path, ref: str = "HEAD") -> tuple[AuthoredCommit, ...]:
        """The non-merge commits reachable from ``ref``, oldest first.

        Authors are read after ``.mailmap``; renames are detected; each commit carries the
        agent lines of its Git AI note when it has a valid one.
        """
        ...
