"""The ``History`` port on the git command line (knowledge-model.md, sections 1 and 2).

One ``git log`` reads every non-merge commit with its author after ``.mailmap``, its
``Co-authored-by`` trailers and, for each file, git's status and line counts. Git AI notes are
read apart, with ``git notes list`` and one ``git cat-file --batch``: a note is untrusted text,
and keeping it out of the delimited log output means no note can corrupt how commits are read.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING, Final

from ukemi.adapters.git_cli import git, safe_ref
from ukemi.domain.authorship import AuthoredCommit, ChangeKind, FileChange, agent_lines_of_note
from ukemi.domain.errors import VcsError

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Mapping
    from pathlib import Path

NOTES_REF: Final = "refs/notes/ai"
MAX_NOTE_BYTES: Final = 1024 * 1024  # an authorship log of this size is not a real one
MAX_SOURCE_BYTES: Final = 5 * 1024 * 1024  # a larger file is generated code, not a module
_RECORD: Final = "\x1e"
_FIELD: Final = "\x1f"
_TRAILER: Final = "\x1d"
_HEADER_END: Final = _FIELD + "\x00"
_HEADER_FIELDS: Final = 5
# The trailers come last: a value holding the field separator cannot shift the other fields.
_FORMAT: Final = (
    "--format=%x1e%H%x1f%aN%x1f%aE%x1f%aI%x1f"
    "%(trailers:key=Co-authored-by,valueonly,separator=%x1d)%x1f"
)
_KINDS: Final = {kind.value: kind for kind in ChangeKind}
_MOVES: Final = frozenset({ChangeKind.RENAMED, ChangeKind.COPIED})
_MOVE_PATHS: Final = 2  # a rename or a copy names the old path, then the new one
_NUMSTAT_TABS: Final = 2  # added, deleted, path
_BATCH_HEADER: Final = 3  # sha, type, size


class GitHistory:
    """``History`` implementation using the git executable."""

    def commits(self, repo: Path, ref: str = "HEAD") -> tuple[AuthoredCommit, ...]:
        """The non-merge commits reachable from ``ref``, oldest first.

        Raises:
            VcsError: git failed, or its output is not what the format asks for.
        """
        args = ["log", safe_ref(ref), "--no-merges", "--reverse", "--use-mailmap"]
        args += ["--find-renames", "--raw", "--numstat", "-z", _FORMAT, "--"]
        out = git(args, cwd=repo).stdout.decode("utf-8", errors="replace")
        notes = self._agent_lines(repo)
        subjects = self._subjects(repo, ref)
        return tuple(
            replace(commit, subject=subjects.get(commit.sha, ""))
            for commit in (_commit(chunk, notes) for chunk in out.split(_RECORD)[1:])
        )

    def _subjects(self, repo: Path, ref: str) -> dict[str, str]:
        """The subject of each non-merge commit, read apart from the main log.

        A subject is free text that may hold any separator but NUL, which git forbids in a
        message: one NUL-separated record per commit keeps it from shifting other fields.
        """
        args = ["log", safe_ref(ref), "--no-merges", "-z", "--format=%H%x1f%s", "--"]
        out = git(args, cwd=repo).stdout.decode("utf-8", errors="replace")
        records = (record.partition(_FIELD) for record in out.split("\x00") if record)
        return {sha: subject for sha, _, subject in records}

    def files(self, repo: Path, ref: str = "HEAD") -> tuple[str, ...]:
        """The paths of every file in the tree of ``ref``."""
        out = git(["ls-tree", "-r", "-z", "--name-only", safe_ref(ref)], cwd=repo).stdout
        return tuple(path for path in out.decode("utf-8", errors="replace").split("\x00") if path)

    def texts(self, repo: Path, ref: str, paths: Collection[str]) -> dict[str, str]:
        """The content of each path at ``ref``, read in one ``cat-file --batch``.

        A path holding a newline cannot be asked for in a batch, and a file over
        ``MAX_SOURCE_BYTES`` is not a module: both are left out, as missing paths are.
        """
        wanted = [path for path in sorted(paths) if "\n" not in path]
        if not wanted:
            return {}
        commit = safe_ref(ref)
        batch = "".join(f"{commit}:{path}\n" for path in wanted).encode()
        out = git(["cat-file", "--batch"], cwd=repo, stdin=batch).stdout
        found: dict[str, str] = {}
        for path, (_, content) in zip(wanted, _batch_objects(out, MAX_SOURCE_BYTES), strict=True):
            if content is not None:
                found[path] = content.decode("utf-8", errors="replace")
        return found

    def _agent_lines(self, repo: Path) -> dict[str, dict[str, int]]:
        """The agent lines of each commit that has a valid Git AI note, by commit sha."""
        listed = git(["notes", f"--ref={NOTES_REF}", "list"], cwd=repo, check=False)
        if listed.returncode != 0:  # no notes ref: nothing to read
            return {}
        commit_of = {}
        for line in listed.stdout.decode("ascii", errors="replace").splitlines():
            blob, _, commit = line.partition(" ")
            commit_of[safe_ref(blob)] = commit
        if not commit_of:
            return {}
        batch = "".join(f"{blob}\n" for blob in commit_of).encode()
        out = git(["cat-file", "--batch"], cwd=repo, stdin=batch).stdout
        found: dict[str, dict[str, int]] = {}
        for blob, content in _batch_objects(out, MAX_NOTE_BYTES):
            lines = (
                None if content is None else agent_lines_of_note(content.decode("utf-8", "replace"))
            )
            if lines is not None and blob in commit_of:
                found[commit_of[blob]] = lines
        return found


def _commit(chunk: str, notes: Mapping[str, dict[str, int]]) -> AuthoredCommit:
    header, end, body = chunk.partition(_HEADER_END)
    fields = header.split(_FIELD, _HEADER_FIELDS - 1)
    if not end or len(fields) != _HEADER_FIELDS:
        raise VcsError("git log printed a commit in an unexpected format")
    sha, name, email, date, trailers = fields
    co_authors = tuple(value.strip() for value in trailers.split(_TRAILER) if value.strip())
    files = tuple(_file_changes(body.split("\x00")))
    return AuthoredCommit(
        sha, datetime.fromisoformat(date), name, email, co_authors, files, notes.get(sha)
    )


def _file_changes(tokens: list[str]) -> Iterator[FileChange]:
    """Join git's ``--raw`` entries (status, paths) with its ``--numstat`` ones (counts).

    With ``-z``, a raw entry is ``:modes shas STATUS``, then one path, or two for a rename or
    a copy; a numstat entry is ``added<TAB>deleted<TAB>path``, or with an empty path followed
    by the two paths of a rename.
    """
    kinds: dict[str, tuple[ChangeKind, str | None]] = {}
    counts: dict[str, tuple[int, int]] = {}
    index = 0
    while index < len(tokens):
        token = tokens[index].lstrip("\n")
        if token.startswith(":"):
            index = _read_raw(tokens, index, kinds)
        elif token.count("\t") >= _NUMSTAT_TABS:
            index = _read_numstat(tokens, index, counts)
        else:
            index += 1
    for path, (kind, previous) in kinds.items():
        added, deleted = counts.get(path, (0, 0))
        yield FileChange(path, kind, added, deleted, previous)


def _read_raw(
    tokens: list[str], index: int, kinds: dict[str, tuple[ChangeKind, str | None]]
) -> int:
    """Record the raw entry at ``index``; return the index of the next entry."""
    kind = _KINDS.get(tokens[index].rsplit(" ", 1)[-1][:1])
    count = _MOVE_PATHS if kind in _MOVES else 1
    paths = tokens[index + 1 : index + 1 + count]
    if kind is not None and len(paths) == count:
        kinds[paths[-1]] = (kind, paths[0] if count == _MOVE_PATHS else None)
    return index + 1 + count


def _read_numstat(tokens: list[str], index: int, counts: dict[str, tuple[int, int]]) -> int:
    """Record the numstat entry at ``index``; return the index of the next entry."""
    added, deleted, path = tokens[index].lstrip("\n").split("\t", 2)
    if path:
        counts[path] = (_lines(added), _lines(deleted))
        return index + 1
    if index + _MOVE_PATHS < len(tokens):  # a rename: old path, then new path
        counts[tokens[index + _MOVE_PATHS]] = (_lines(added), _lines(deleted))
    return index + 1 + _MOVE_PATHS


def _lines(count: str) -> int:
    return int(count) if count.isdigit() else 0  # "-" for a binary file


def _batch_objects(out: bytes, limit: int) -> Iterator[tuple[str, bytes | None]]:
    """Objects printed by ``git cat-file --batch``, one per request, in order.

    Each is ``<sha> <type> <size>`` then the bytes; a missing object is ``<name> missing``.
    Content is None for a missing object, and for one larger than ``limit``.
    """
    position = 0
    while position < len(out):
        newline = out.index(b"\n", position)
        header = out[position:newline].decode("utf-8", errors="replace").split()
        position = newline + 1
        if len(header) != _BATCH_HEADER or not header[2].isdigit():
            yield (header[0] if header else ""), None
            continue
        size = int(header[2])
        yield header[0], (out[position : position + size] if size <= limit else None)
        position += size + 1
