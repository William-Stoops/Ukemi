"""The place where exercises are published and attempts are submitted.

In the MVP the forge is GitHub (milestone M2); ``ukemi try`` uses a local forge made of a bare
git repository plus JSON files, so the whole cycle runs without GitHub.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime
    from pathlib import Path


@dataclass(frozen=True, slots=True)
class BranchHead:
    """A branch and the commit it points to."""

    name: str
    sha: str
    committed_at: datetime


@dataclass(frozen=True, slots=True)
class PullRequest:
    """A submission: an answer branch proposed against an exercise branch."""

    number: int
    author: str
    base_branch: str
    head_branch: str
    base_sha: str
    head_sha: str
    draft: bool


class Forge(Protocol):
    """Branches, issues, comments and pull requests of the exercise repository."""

    @property
    def repository_path(self) -> Path:
        """Local git repository holding the branches (a clone on GitHub runners)."""
        ...

    def is_private(self) -> bool:
        """Tell whether the exercise repository is private."""
        ...

    def branch(self, name: str) -> BranchHead | None:
        """Return the branch head, or None if the branch does not exist."""
        ...

    def branch_names(self, prefix: str) -> tuple[str, ...]:
        """Names of the branches that start with ``prefix``, sorted."""
        ...

    def publish_tree(self, branch: str, tree: Path, message: str) -> BranchHead:
        """Commit ``tree`` as a single commit without parent history on a new branch."""
        ...

    def create_branch(self, name: str, from_branch: str) -> BranchHead:
        """Create ``name`` at the head of ``from_branch``."""
        ...

    def add_empty_commit(self, branch: str, message: str) -> BranchHead:
        """Add an empty commit authored by the automation account (the trusted start time)."""
        ...

    def commit_tree(self, branch: str, tree: Path, message: str, author: str) -> BranchHead:
        """Commit ``tree`` on top of ``branch`` as ``author`` (a participant push)."""
        ...

    def export_branch(self, branch: str, dest: Path) -> None:
        """Write the tree of ``branch`` into the empty directory ``dest``."""
        ...

    def export_bundle(self, branch: str, dest: Path) -> None:
        """Write a git bundle of ``branch`` alone, with its history, to the file ``dest``."""
        ...

    def open_issue(self, title: str, body: str, labels: Sequence[str]) -> int:
        """Open an issue and return its number."""
        ...

    def comment(self, number: int, body: str) -> None:
        """Comment on an issue or pull request."""
        ...

    def open_pull_request(
        self, head_branch: str, base_branch: str, author: str, *, draft: bool = False
    ) -> PullRequest:
        """Open a pull request from ``head_branch`` to ``base_branch``."""
        ...

    def delete_branch(self, name: str) -> None:
        """Delete a branch (compensating action of a failed publication)."""
        ...

    def bot_commit(self, branch: str, subject: str) -> BranchHead | None:
        """The commit on ``branch`` with this subject authored by the automation account.

        On GitHub this is a commit created through the API with the workflow token, which
        GitHub marks verified; it is the trusted start time of an attempt (spec 8.1).
        """
        ...
