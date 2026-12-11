"""Who wrote each change of a module: a person, or an AI agent (knowledge-model.md, section 2).

A change written by an agent is nobody's knowledge, not even the knowledge of the person who
committed it. Three sources say so, in order: a Git AI note on the commit (line-level), an agent
named in a ``Co-authored-by`` trailer, or an agent as the commit's author.

Notes and trailers come from the repository and are untrusted: they are parsed, never executed,
and anything malformed is ignored rather than trusted.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from ukemi.domain.profiling import is_agent_commit

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from datetime import datetime

GIT_AI_SCHEMA: Final = re.compile(r"^authorship/3\.\d+\.\d+$")
_AI_KEY: Final = re.compile(r"^(?:s_[0-9a-f]{14}::t_[0-9a-f]{14}|[0-9a-f]{16}|[0-9a-f]{7})$")
_HUMAN_KEY: Final = re.compile(r"^h_[0-9a-f]{14}$")
_RANGE: Final = re.compile(r"^(\d+)(?:-(\d+))?$")
_DIVIDER: Final = "---"
_INDENT: Final = "  "
BOT_SUFFIX: Final = "[bot]"


class Author(StrEnum):
    """Who wrote a change."""

    HUMAN = "human"
    AGENT = "agent"


class ChangeKind(StrEnum):
    """What a commit did to a file (git's raw status letters)."""

    ADDED = "A"
    MODIFIED = "M"
    DELETED = "D"
    RENAMED = "R"
    COPIED = "C"
    TYPE_CHANGED = "T"


@dataclass(frozen=True, slots=True)
class FileChange:
    """One file in one commit, with its path before a rename or a copy."""

    path: str
    kind: ChangeKind
    added: int
    deleted: int
    previous_path: str | None = None


@dataclass(frozen=True, slots=True)
class AuthoredCommit:
    """A non-merge commit as the knowledge model reads it.

    ``agent_lines`` maps a path to the lines a Git AI note attributes to an agent in this
    commit; it is None when the commit has no valid note, so that trailers decide instead.
    ``subject`` is the first line of the message, read only to tell a fix (12.6).
    """

    sha: str
    authored_at: datetime
    author_name: str
    author_email: str
    co_authors: tuple[str, ...]
    files: tuple[FileChange, ...]
    agent_lines: Mapping[str, int] | None = None
    subject: str = ""


def change_author(
    commit: AuthoredCommit, change: FileChange, known_agents: tuple[str, ...]
) -> Author:
    """Tell whether ``change`` was written by a person or by an agent.

    A Git AI note decides when there is one: the change is an agent's when agent lines are at
    least half of the lines it adds; a change that only removes lines is a person's. Without a
    note, the whole commit is an agent's when a trailer or its author names a known agent, or
    when its author is a ``[bot]`` account.
    """
    if commit.agent_lines is not None:
        agent = min(commit.agent_lines.get(change.path, 0), change.added)
        return Author.AGENT if change.added and 2 * agent >= change.added else Author.HUMAN
    if is_agent_commit(commit.co_authors, known_agents):
        return Author.AGENT
    identity = f"{commit.author_name} <{commit.author_email}>"
    if commit.author_name.endswith(BOT_SUFFIX) or is_agent_commit((identity,), known_agents):
        return Author.AGENT
    return Author.HUMAN


def agent_added(commit: AuthoredCommit, change: FileChange, known_agents: tuple[str, ...]) -> int:
    """The lines of ``change`` an agent added (knowledge-model.md, 12.2).

    With a Git AI note, the lines it attests to an AI key, at most the lines added, even in a
    change that is a person's; without one, all the lines of an agent change, none of a person's.
    """
    if commit.agent_lines is not None:
        return min(commit.agent_lines.get(change.path, 0), change.added)
    return change.added if change_author(commit, change, known_agents) is Author.AGENT else 0


def unknown_co_authors(
    commits: Iterable[AuthoredCommit], known_agents: tuple[str, ...]
) -> tuple[str, ...]:
    """The ``Co-authored-by`` values that name no known agent, sorted, each once.

    Their commits stay their authors' own. A person pairing is one of them, and so is an agent
    missing from ``known_agents``: the report counts them, and the command lists them so that
    the list can be completed (knowledge-model.md, section 2).
    """
    return tuple(
        sorted(
            {
                value
                for commit in commits
                for value in commit.co_authors
                if not is_agent_commit((value,), known_agents)
            }
        )
    )


def agent_lines_of_note(note: str) -> dict[str, int] | None:
    """Lines attributed to an agent, per path, in a Git AI note (Git AI Standard v3.0.0).

    The note's attestation section lists paths, each followed by indented entries of an
    attestation key and line ranges. Keys of AI sessions (``s_…::t_…``, or legacy bare
    hexadecimal) count; keys of known humans (``h_…``) and untracked lines do not.

    Returns:
        The count per path, or None when the note is not a valid ``authorship/3.x`` log.
    """
    lines = note.splitlines()
    if _DIVIDER not in lines:
        return None
    cut = lines.index(_DIVIDER)
    if not _is_v3("\n".join(lines[cut + 1 :])):
        return None
    counts: dict[str, int] = {}
    path: str | None = None
    for line in lines[:cut]:
        if not line.strip():
            continue
        if not line.startswith(_INDENT):
            path = _unquote(line)
            continue
        key, _, ranges = line[len(_INDENT) :].partition(" ")
        attested = _count_lines(ranges)
        if path is not None and attested is not None and _AI_KEY.match(key):
            counts[path] = counts.get(path, 0) + attested
        elif path is None or attested is None or not _HUMAN_KEY.match(key):
            return None  # an entry the standard does not allow: trust none of the note
    return counts


def _is_v3(metadata: str) -> bool:
    try:
        parsed = json.loads(metadata)
    except json.JSONDecodeError:
        return False
    version = parsed.get("schema_version") if isinstance(parsed, dict) else None
    return isinstance(version, str) and GIT_AI_SCHEMA.match(version) is not None


def _unquote(line: str) -> str:
    quoted = line.startswith('"') and line.endswith('"') and len(line) > 1
    return line[1:-1] if quoted else line  # paths with spaces are quoted


def _count_lines(ranges: str) -> int | None:
    """Lines in ``1-4,9,12-14``, or None when the specification is malformed."""
    total = 0
    for part in ranges.split(","):
        match = _RANGE.match(part)
        if match is None:
            return None
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start:
            return None
        total += end - start + 1
    return total
