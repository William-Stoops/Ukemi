"""A forge on the local file system, so ``ukemi try`` runs the whole cycle without GitHub.

Branches live in a bare git repository (``exercises.git``); issues, comments and pull requests
in ``forge.json``. Commits are written with plumbing commands and a temporary index, so no
working copy is ever checked out.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ukemi.adapters.git_cli import GitCli, git
from ukemi.domain.errors import ForgeError, VcsError
from ukemi.ports.forge import BranchHead, PullRequest

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ukemi.ports.clock import Clock

BOT_NAME: Final = "ukemi-bot"
BOT_EMAIL: Final = "ukemi-bot@localhost"
_ZERO: Final = "0" * 40


class LocalForge:
    """``Forge`` implementation backed by a directory."""

    def __init__(self, root: Path, clock: Clock, vcs: GitCli | None = None) -> None:
        """Open (or create) a local forge in ``root``."""
        self._root = root
        self._clock = clock
        self._vcs = vcs or GitCli()
        self._repo = root / "exercises.git"
        self._state_file = root / "forge.json"
        if not self._repo.exists():
            root.mkdir(parents=True, exist_ok=True)
            git(["init", "--quiet", "--bare", "--initial-branch=main", str(self._repo)])
        if not self._state_file.exists():
            self._save({"next_number": 1, "issues": [], "pulls": []})

    @property
    def repository_path(self) -> Path:
        """The bare repository holding every branch."""
        return self._repo

    def is_private(self) -> bool:
        """A local forge is never published anywhere."""
        return True

    # ------------------------------------------------------------------ state

    def _load(self) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads(self._state_file.read_text(encoding="utf-8"))
        return loaded

    def _save(self, state: dict[str, Any]) -> None:
        self._state_file.write_text(json.dumps(state, indent=2, default=str) + "\n", "utf-8")

    def _next_number(self, state: dict[str, Any]) -> int:
        number = int(state["next_number"])
        state["next_number"] = number + 1
        return number

    # ------------------------------------------------------------------ git

    def _identity(self, name: str, email: str) -> dict[str, str]:
        stamp = self._clock.now().isoformat()
        return {
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": BOT_NAME if name != BOT_NAME else name,
            "GIT_COMMITTER_EMAIL": BOT_EMAIL,
            "GIT_AUTHOR_DATE": stamp,
            "GIT_COMMITTER_DATE": stamp,
        }

    def _write_tree(self, tree: Path) -> str:
        with tempfile.TemporaryDirectory(prefix="ukemi-forge-index-") as scratch:
            env = {"GIT_INDEX_FILE": str(Path(scratch) / "index")}
            base = ["--git-dir", str(self._repo), "--work-tree", str(tree)]
            git([*base, "add", "--all", "--force", "."], env=env)
            return git([*base, "write-tree"], env=env).stdout.decode().strip()

    def _commit(
        self, tree_sha: str, message: str, parent: str | None, name: str, email: str
    ) -> str:
        args = ["--git-dir", str(self._repo), "commit-tree", tree_sha, "-m", message]
        if parent:
            args += ["-p", parent]
        return git(args, env=self._identity(name, email)).stdout.decode().strip()

    def _update_ref(self, branch: str, new: str, old: str) -> None:
        self._check_branch_name(branch)
        git(["--git-dir", str(self._repo), "update-ref", f"refs/heads/{branch}", new, old])

    @staticmethod
    def _check_branch_name(branch: str) -> None:
        result = git(["check-ref-format", f"refs/heads/{branch}"], check=False)
        if result.returncode != 0 or branch.startswith("-"):
            raise ForgeError(f"invalid branch name {branch!r}")

    def branch(self, name: str) -> BranchHead | None:
        """Return the head of a branch, or None."""
        self._check_branch_name(name)
        result = git(
            [
                "--git-dir",
                str(self._repo),
                "rev-parse",
                "--verify",
                "--quiet",
                f"refs/heads/{name}",
            ],
            check=False,
        )
        if result.returncode != 0:
            return None
        head = self._vcs.head(self._repo, result.stdout.decode().strip())
        return BranchHead(name, head.sha, head.committed_at)

    def branch_names(self, prefix: str) -> tuple[str, ...]:
        """Names of the branches that start with ``prefix``, sorted."""
        listing = ["for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads/"]
        out = git(["--git-dir", str(self._repo), *listing]).stdout.decode()
        return tuple(sorted(name for name in out.splitlines() if name.startswith(prefix)))

    def export_bundle(self, branch: str, dest: Path) -> None:
        """Write a git bundle of ``branch`` alone, with its history, to the file ``dest``.

        Only ``refs/heads/<branch>`` is named, so the bundle holds no other branch: not the
        exercise branch by name, and never another participant's answer.
        """
        self._require(branch)
        dest.unlink(missing_ok=True)
        bundle = ["bundle", "create", "--quiet", str(dest.resolve()), f"refs/heads/{branch}"]
        git(["--git-dir", str(self._repo), *bundle])

    def _require(self, name: str) -> BranchHead:
        found = self.branch(name)
        if found is None:
            raise ForgeError(f"branch {name!r} does not exist")
        return found

    def publish_tree(self, branch: str, tree: Path, message: str) -> BranchHead:
        """Commit ``tree`` as a parentless commit on a new branch."""
        if self.branch(branch) is not None:
            raise ForgeError(f"branch {branch!r} already exists")
        sha = self._commit(self._write_tree(tree), message, None, BOT_NAME, BOT_EMAIL)
        self._update_ref(branch, sha, _ZERO)
        return self._require(branch)

    def create_branch(self, name: str, from_branch: str) -> BranchHead:
        """Create ``name`` at the head of ``from_branch``."""
        source = self._require(from_branch)
        if self.branch(name) is not None:
            raise ForgeError(f"branch {name!r} already exists")
        self._update_ref(name, source.sha, _ZERO)
        return self._require(name)

    def add_empty_commit(self, branch: str, message: str) -> BranchHead:
        """Add an empty commit authored by the bot: the trusted start time."""
        head = self._require(branch)
        tree_sha = (
            git(["--git-dir", str(self._repo), "rev-parse", f"{head.sha}^{{tree}}"])
            .stdout.decode()
            .strip()
        )
        sha = self._commit(tree_sha, message, head.sha, BOT_NAME, BOT_EMAIL)
        self._update_ref(branch, sha, head.sha)
        return self._require(branch)

    def commit_tree(self, branch: str, tree: Path, message: str, author: str) -> BranchHead:
        """Commit ``tree`` on top of ``branch`` as ``author`` (a participant's push)."""
        head = self._require(branch)
        sha = self._commit(
            self._write_tree(tree), message, head.sha, author, f"{author}@users.localhost"
        )
        self._update_ref(branch, sha, head.sha)
        return self._require(branch)

    def export_branch(self, branch: str, dest: Path) -> None:
        """Write the tree of ``branch`` into ``dest``."""
        try:
            self._vcs.export_tree(self._repo, self._require(branch).sha, dest)
        except VcsError as err:
            raise ForgeError(f"cannot export {branch!r}: {err}") from err

    def delete_branch(self, name: str) -> None:
        """Delete a branch if it exists."""
        if self.branch(name) is not None:
            git(["--git-dir", str(self._repo), "update-ref", "-d", f"refs/heads/{name}"])

    def bot_commit(self, branch: str, subject: str) -> BranchHead | None:
        """The newest commit on ``branch`` with this subject authored by the bot."""
        head = self.branch(branch)
        if head is None:
            return None
        out = git(
            ["--git-dir", str(self._repo), "log", "--format=%H%x1f%an%x1f%cI%x1f%s", head.sha]
        ).stdout.decode()
        for line in out.splitlines():
            sha, author, date, found_subject = line.split("\x1f", 3)
            if author == BOT_NAME and found_subject == subject:
                return BranchHead(branch, sha, datetime.fromisoformat(date))
        return None

    # ------------------------------------------------------------------ issues and pulls

    def open_issue(self, title: str, body: str, labels: Sequence[str]) -> int:
        """Record an issue and return its number."""
        state = self._load()
        number = self._next_number(state)
        state["issues"].append(
            {
                "number": number,
                "title": title,
                "body": body,
                "labels": list(labels),
                "comments": [],
                "state": "open",
            }
        )
        self._save(state)
        return number

    def comment(self, number: int, body: str) -> None:
        """Append a comment to an issue or pull request."""
        state = self._load()
        for item in [*state["issues"], *state["pulls"]]:
            if item["number"] == number:
                item["comments"].append({"body": body, "at": self._clock.now().isoformat()})
                self._save(state)
                return
        raise ForgeError(f"no issue or pull request #{number}")

    def comments(self, number: int) -> tuple[str, ...]:
        """Bodies of the comments of an issue or pull request."""
        for item in [*self._load()["issues"], *self._load()["pulls"]]:
            if item["number"] == number:
                return tuple(c["body"] for c in item["comments"])
        raise ForgeError(f"no issue or pull request #{number}")

    def open_pull_request(
        self, head_branch: str, base_branch: str, author: str, *, draft: bool = False
    ) -> PullRequest:
        """Record a pull request between two existing branches."""
        head = self._require(head_branch)
        base = self._require(base_branch)
        state = self._load()
        pull = PullRequest(
            number=self._next_number(state), author=author, base_branch=base_branch,
            head_branch=head_branch, base_sha=base.sha, head_sha=head.sha, draft=draft,
        )  # fmt: skip
        state["pulls"].append({**asdict(pull), "comments": []})
        self._save(state)
        return pull
