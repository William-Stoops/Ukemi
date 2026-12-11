"""Who wrote a change: Git AI notes, agent trailers and agent authors (knowledge-model.md, 2)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ukemi.domain.authorship import (
    Author,
    AuthoredCommit,
    ChangeKind,
    FileChange,
    agent_added,
    agent_lines_of_note,
    change_author,
    unknown_co_authors,
)

AGENTS = ("Claude", "Copilot", "Cursor", "Codex", "Devin")
META = '{"schema_version": "authorship/3.0.0", "sessions": {}}'
NOTE = f"""src/main.py
  s_c9883b05a2487d::t_9f8e7d6c5b4a32 1-10,15-20
  h_31dce776f88375 35-40
"src/my file.py"
  d9978a8723e02b52 1-4,9
  e5be5f8 7
---
{META}
"""


def change(path="src/main.py", added=4, deleted=0):
    return FileChange(path, ChangeKind.MODIFIED, added, deleted)


def commit(*, name="Alice", email="alice@example.com", co_authors=(), agent_lines=None):
    when = datetime(2026, 12, 1, tzinfo=UTC)
    return AuthoredCommit("a" * 40, when, name, email, co_authors, (change(),), agent_lines)


def test_a_note_counts_the_lines_of_ai_sessions_only():
    # Session keys and legacy keys are agents; human keys and untracked lines are not.
    assert agent_lines_of_note(NOTE) == {"src/main.py": 16, "src/my file.py": 6}
    assert agent_lines_of_note(f"---\n{META}\n") == {}


@pytest.mark.parametrize(
    "note",
    [
        NOTE.replace("authorship/3.0.0", "authorship/2.1.0"),  # another schema
        NOTE.replace(META, "not json"),
        NOTE.replace("---\n", ""),  # no metadata section
        NOTE.replace("1-10,15-20", "10-1"),  # a range backwards
        NOTE.replace("h_31dce776f88375", "someone"),  # a key the standard does not define
        "  s_c9883b05a2487d::t_9f8e7d6c5b4a32 1-3\n---\n" + META,  # an entry with no path
    ],
)
def test_a_note_the_standard_does_not_allow_is_not_trusted(note):
    assert agent_lines_of_note(note) is None


@pytest.mark.parametrize(
    ("agent_lines", "added", "deleted", "author"),
    [
        ({"src/main.py": 2}, 4, 0, Author.AGENT),  # half of the added lines
        ({"src/main.py": 1}, 4, 0, Author.HUMAN),
        ({"src/main.py": 9}, 4, 0, Author.AGENT),  # capped at the added lines
        ({"src/other.py": 4}, 4, 0, Author.HUMAN),  # the note names other files
        ({}, 0, 3, Author.HUMAN),  # only removes lines
    ],
)
def test_a_note_decides_line_by_line(agent_lines, added, deleted, author):
    noted = commit(co_authors=("Claude <noreply@anthropic.com>",), agent_lines=agent_lines)
    assert change_author(noted, change(added=added, deleted=deleted), AGENTS) is author


@pytest.mark.parametrize(
    ("written", "author"),
    [
        (commit(), Author.HUMAN),
        (commit(co_authors=("Claude <noreply@anthropic.com>",)), Author.AGENT),
        (commit(co_authors=("Bob <bob@example.com>",)), Author.HUMAN),
        (commit(name="dependabot[bot]", email="49699333+dependabot[bot]@x"), Author.AGENT),
        (commit(name="Cursor Agent", email="cursoragent@cursor.com"), Author.AGENT),
    ],
)
def test_without_a_note_trailers_and_authors_decide_for_the_whole_commit(written, author):
    assert change_author(written, change(), AGENTS) is author


def test_trailers_that_name_no_known_agent_are_listed_once_each():
    commits = [
        commit(co_authors=("Claude <noreply@anthropic.com>", "Bob <bob@example.com>")),
        commit(co_authors=("Windsurf <bot@windsurf.com>", "Bob <bob@example.com>")),
        commit(name="Cursor Agent", email="cursoragent@cursor.com"),
    ]
    assert unknown_co_authors(commits, AGENTS) == (
        "Bob <bob@example.com>",
        "Windsurf <bot@windsurf.com>",
    )
    assert unknown_co_authors(commits, (*AGENTS, "windsurf")) == ("Bob <bob@example.com>",)


@pytest.mark.parametrize(
    ("written", "agent"),
    [
        (commit(), 0),
        (commit(co_authors=("Claude <noreply@anthropic.com>",)), 4),  # the whole change
        (commit(agent_lines={"src/main.py": 1}), 1),  # a note, even in a person's change
        (commit(agent_lines={"src/main.py": 9}), 4),  # never more than the lines added
        (
            commit(co_authors=("Claude <noreply@anthropic.com>",), agent_lines={}),
            0,
        ),  # the note decides
    ],
)
def test_the_lines_an_agent_added(written, agent):
    assert agent_added(written, change(), AGENTS) == agent
