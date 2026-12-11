"""The ``Vcs`` port on the git command line.

Every call disables hooks and fsmonitor, so a repository's own configuration cannot make git run
a program. Submissions are read with ``cat-file``: their files are never checked out.
"""

from __future__ import annotations

import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final

from ukemi.adapters._process import CommandResult, run_command
from ukemi.domain.errors import VcsError
from ukemi.domain.models import ChangedPath, ChangeStatus, CommitRecord
from ukemi.domain.paths import UnsafePathError, normalize_relative
from ukemi.ports.vcs import HeadInfo

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

GIT_TIMEOUT_S: Final = 300.0
_SAFE_CONFIG: Final = (
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.quotePath=false",
    "-c",
    "commit.gpgSign=false",
    "-c",
    "core.autocrlf=false",
)
_GIT_ENV: Final = {"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", "GIT_PAGER": "cat"}
_RECORD: Final = "\x1e"
_FIELD: Final = "\x1f"
_TRAILER: Final = "\x1d"
_BLAME_HEADER: Final = re.compile(r"^([0-9a-f]{40}) \d+ \d+(?: \d+)?$")
_STATUS: Final = {"A": ChangeStatus.ADDED, "M": ChangeStatus.MODIFIED, "D": ChangeStatus.DELETED}
_GITHUB_URL: Final = re.compile(
    r"^(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"(?P<slug>[A-Za-z0-9-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$"
)
_SHA_LIKE: Final = re.compile(r"^[0-9A-Za-z._/@^~{}-]+$")


def git(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    stdin: bytes | None = None,
    timeout_s: float = GIT_TIMEOUT_S,
    check: bool = True,
) -> CommandResult:
    """Run one git command with the safe configuration.

    Raises:
        VcsError: git is missing, timed out, or (with ``check``) exited non-zero.
    """
    try:
        result = run_command(
            ["git", *_SAFE_CONFIG, *args],
            cwd=cwd,
            env={**_GIT_ENV, **(env or {})},
            stdin=stdin,
            timeout_s=timeout_s,
        )
    except FileNotFoundError as err:
        raise VcsError("git is not installed or not in PATH") from err
    if result.timed_out:
        raise VcsError(f"git {args[0]} timed out after {timeout_s:.0f} s")
    if check and result.returncode != 0:
        raise VcsError(f"git {args[0]} failed: {result.stderr_tail(500)}")
    return result


def safe_ref(value: str) -> str:
    """Return ``value`` if it can only be a revision, never an option or an expression.

    Raises:
        VcsError: It is empty, starts with ``-`` or holds unexpected characters.
    """
    if not value or value.startswith("-") or not _SHA_LIKE.match(value):
        raise VcsError(f"refusing suspicious git revision {value!r}")
    return value


def _path(value: str) -> str:
    try:
        return normalize_relative(value)
    except UnsafePathError as err:
        raise VcsError(str(err)) from err


class GitCli:
    """``Vcs`` implementation using the git executable."""

    def head(self, repo: Path, ref: str = "HEAD") -> HeadInfo:
        """Resolve ``ref`` to a commit sha and its committer date."""
        out = git(["log", "-1", "--format=%H%x1f%cI", safe_ref(ref), "--"], cwd=repo).stdout
        sha, _, date = out.decode().strip().partition(_FIELD)
        return HeadInfo(sha=sha, committed_at=datetime.fromisoformat(date))

    def git_dir(self, repo: Path) -> Path:
        """Absolute git directory of a working copy or bare repository."""
        out = git(["rev-parse", "--absolute-git-dir"], cwd=repo).stdout
        return Path(out.decode().strip())

    def export_tree(self, repo: Path, commit: str, dest: Path) -> None:
        """Write the tracked files of ``commit`` into ``dest``; symbolic links are dropped.

        Uses a temporary index and ``checkout-index`` rather than ``git archive``, so
        ``export-ignore`` attributes cannot hide test files from the copy.
        """
        dest.mkdir(parents=True, exist_ok=True)
        if any(dest.iterdir()):
            raise VcsError(f"export destination is not empty: {dest}")
        git_dir = self.git_dir(repo)
        with tempfile.TemporaryDirectory(prefix="ukemi-index-") as scratch:
            env = {"GIT_INDEX_FILE": str(Path(scratch) / "index")}
            base = ["--git-dir", str(git_dir), "--work-tree", str(dest)]
            git([*base, "read-tree", safe_ref(commit)], env=env)
            git([*base, "checkout-index", "--all", "--force"], env=env)
        for path in sorted(dest.rglob("*"), reverse=True):
            if path.is_symlink():
                path.unlink()

    def history(self, repo: Path, commit: str, since: datetime) -> tuple[CommitRecord, ...]:
        """Non-merge commits reachable from ``commit`` after ``since``, with touched paths."""
        trailer = f"%(trailers:key=Co-authored-by,valueonly,separator={'%x1d'})"
        fmt = f"--format=%x1e%H%x1f%cI%x1f{trailer}%x1f"
        out = git(
            [
                "log",
                safe_ref(commit),
                "--no-merges",
                f"--since={since.isoformat()}",
                fmt,
                "--name-only",
                "--",
            ],
            cwd=repo,
        ).stdout.decode("utf-8", errors="replace")
        records: list[CommitRecord] = []
        for chunk in out.split(_RECORD)[1:]:
            sha, date, trailers, rest = chunk.split(_FIELD, 3)
            paths = tuple(line for line in rest.splitlines() if line.strip())
            co_authors = tuple(t.strip() for t in trailers.split(_TRAILER) if t.strip())
            records.append(CommitRecord(sha, datetime.fromisoformat(date), co_authors, paths))
        return tuple(records)

    def blame(self, repo: Path, commit: str, path: str) -> tuple[str, ...]:
        """Sha of the commit that last changed each line of ``path`` at ``commit``."""
        out = git(
            ["blame", "--porcelain", safe_ref(commit), "--", _path(path)], cwd=repo
        ).stdout.decode("utf-8", errors="replace")
        shas: list[str] = []
        for line in out.splitlines():
            match = _BLAME_HEADER.match(line)
            if match:
                shas.append(match.group(1))
        return tuple(shas)

    def co_authors(self, repo: Path, shas: Collection[str]) -> Mapping[str, tuple[str, ...]]:
        """``Co-authored-by`` values of each given commit."""
        if not shas:
            return {}
        trailer = "%(trailers:key=Co-authored-by,valueonly,separator=%x1d)"
        stdin = "".join(f"{safe_ref(sha)}\n" for sha in sorted(shas)).encode()
        out = git(
            ["log", "--no-walk=unsorted", "--stdin", f"--format=%x1e%H%x1f{trailer}"],
            cwd=repo,
            stdin=stdin,
        ).stdout.decode("utf-8", errors="replace")
        found: dict[str, tuple[str, ...]] = {}
        for chunk in out.split(_RECORD)[1:]:
            sha, _, trailers = chunk.partition(_FIELD)
            found[sha] = tuple(t.strip() for t in trailers.split(_TRAILER) if t.strip())
        return found

    def changed_paths(self, repo: Path, base: str, head: str) -> tuple[ChangedPath, ...]:
        """Paths differing between ``base`` and ``head``; renames appear as delete plus add.

        Statuses other than added, modified and deleted (type changes) are reported as
        modified with their new mode, so the file policy can refuse them.
        """
        out = git(
            [
                "diff",
                "--raw",
                "--no-renames",
                "-z",
                "--no-ext-diff",
                safe_ref(base),
                safe_ref(head),
                "--",
            ],
            cwd=repo,
        ).stdout.decode("utf-8", errors="surrogateescape")
        fields = out.split("\x00")
        changes: list[ChangedPath] = []
        for meta, path in zip(fields[0::2], fields[1::2], strict=False):
            if not meta.startswith(":"):
                continue
            _old_mode, new_mode, _old, _new, status = meta[1:].split(" ")
            changes.append(
                ChangedPath(path, _STATUS.get(status[:1], ChangeStatus.MODIFIED), new_mode)
            )
        return tuple(changes)

    def read_file(self, repo: Path, commit: str, path: str) -> bytes | None:
        """Content of a file at a commit, read from the object database, or None if absent."""
        spec = f"{safe_ref(commit)}:{_path(path)}"
        if git(["cat-file", "-e", spec], cwd=repo, check=False).returncode != 0:
            return None
        return git(["cat-file", "blob", spec], cwd=repo).stdout

    def origin_slug(self, repo: Path) -> str | None:
        """``owner/name`` of a GitHub ``origin`` remote."""
        result = git(["remote", "get-url", "origin"], cwd=repo, check=False)
        if result.returncode != 0:
            return None
        match = _GITHUB_URL.match(result.stdout.decode().strip())
        return match.group("slug") if match else None

    def apply_patch(self, tree: Path, patch: str) -> None:
        """Apply a unified diff to a plain directory (no repository needed).

        Raises:
            VcsError: The patch does not apply.
        """
        result = git(
            ["apply", "--whitespace=nowarn", "-"],
            cwd=tree,
            # Never let git discover an enclosing repository and apply relative to its root.
            env={"GIT_CEILING_DIRECTORIES": str(tree.resolve().parent)},
            stdin=patch.encode(),
            check=False,
        )
        if result.returncode != 0:
            raise VcsError(f"the patch does not apply: {result.stderr_tail(500)}")
