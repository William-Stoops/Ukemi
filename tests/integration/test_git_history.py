"""``GitHistory`` on a real repository: authors after .mailmap, renames, trailers, Git AI notes."""

from __future__ import annotations

import pytest

from tests.conftest import git
from ukemi.adapters.git_history import GitHistory
from ukemi.domain.authorship import Author, ChangeKind, FileChange, change_author
from ukemi.domain.errors import VcsError

pytestmark = pytest.mark.git

AGENTS = ("Claude", "Copilot", "Cursor", "Codex", "Devin")
ALICE = "Alice <alice@old.example>"
NOTE = (
    "src/c.py\n  s_c9883b05a2487d::t_9f8e7d6c5b4a32 1-2\n---\n"
    '{"schema_version": "authorship/3.0.0"}\n'
)


def commit(repo, message, *, author, date, trailer=None):
    git(repo, "add", "--all")
    extra = ["-m", trailer] if trailer else []
    git(repo, "commit", "-q", f"--author={author}", "-m", message, *extra, date=date)


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    git(repo, "init", "-q", "--initial-branch=main")
    (repo / "src/a.py").write_text("".join(f"value_{i} = {i}\n" for i in range(12)))
    (repo / "src/b.py").write_text("B = 1\n")
    commit(repo, "create", author=ALICE, date="2026-01-01T10:00:00+00:00")
    with (repo / "src/a.py").open("a") as source:
        source.write("value_12 = 12\n")
    commit(
        repo, "agent", author="Bob <bob@example.com>", date="2026-02-01T10:00:00+00:00",
        trailer="Co-authored-by: Claude <noreply@anthropic.com>",
    )  # fmt: skip
    git(repo, "checkout", "-q", "-b", "side")
    (repo / "src/b.py").write_text("B = 2\n")
    commit(repo, "side", author="Bob <bob@example.com>", date="2026-02-10T10:00:00+00:00")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge", "side", date="2026-02-11T10:00:00+00:00")
    git(repo, "mv", "src/a.py", "src/core.py")
    with (repo / "src/core.py").open("a") as source:
        source.write("value_13 = 13\n")
    (repo / ".mailmap").write_text("Alice <alice@example.com> <alice@old.example>\n")
    commit(repo, "rename", author=ALICE, date="2026-03-01T10:00:00+00:00")
    (repo / "src/c.py").write_text("C = 1\nD = 2\nE = 3\n")
    commit(repo, "noted", author=ALICE, date="2026-04-01T10:00:00+00:00")
    git(repo, "notes", "--ref=ai", "add", "-m", NOTE, "HEAD")
    git(repo, "notes", "--ref=ai", "add", "-m", "x\x1e\x1fforged\n---\n{}", "HEAD~1")
    return repo


def test_commits_come_oldest_first_without_merges_and_with_mailmap(repo):
    commits = GitHistory().commits(repo)
    assert [c.authored_at.month for c in commits] == [1, 2, 2, 3, 4]
    created, agent, side, renamed, _ = commits
    assert (created.author_name, created.author_email) == ("Alice", "alice@example.com")
    assert created.files == (
        FileChange("src/a.py", ChangeKind.ADDED, 12, 0),
        FileChange("src/b.py", ChangeKind.ADDED, 1, 0),
    )
    assert agent.co_authors == ("Claude <noreply@anthropic.com>",)
    assert change_author(agent, agent.files[0], AGENTS) is Author.AGENT
    assert side.files == (FileChange("src/b.py", ChangeKind.MODIFIED, 1, 1),)
    moved = [f for f in renamed.files if f.path == "src/core.py"]
    assert moved == [FileChange("src/core.py", ChangeKind.RENAMED, 1, 0, "src/a.py")]


def test_each_commit_carries_its_subject_whatever_it_holds(repo):
    (repo / "src/b.py").write_text("B = 3\n")
    # A subject is free text: the separators of the main log must not shift any field.
    commit(
        repo,
        'fix(api): round \x1f"half" \x1eup\n\nWhy.',
        author=ALICE,
        date="2026-05-01T10:00:00+00:00",
    )
    commits = GitHistory().commits(repo)
    assert [c.subject for c in commits] == [
        "create", "agent", "side", "rename", "noted", 'fix(api): round \x1f"half" \x1eup',
    ]  # fmt: skip
    assert commits[-1].files == (FileChange("src/b.py", ChangeKind.MODIFIED, 1, 1),)


def test_a_git_ai_note_gives_the_agent_lines_and_a_forged_one_is_ignored(repo):
    commits = GitHistory().commits(repo)
    noted, renamed = commits[-1], commits[-2]
    assert noted.agent_lines == {"src/c.py": 2}
    assert change_author(noted, noted.files[0], AGENTS) is Author.AGENT  # 2 of 3 added lines
    assert renamed.agent_lines is None  # its note is not an authorship log
    assert all(c.agent_lines is None for c in commits[:-1])


def test_a_repository_without_notes_and_a_suspicious_revision(repo, tmp_path):
    bare = tmp_path / "plain"
    git(tmp_path, "clone", "-q", str(repo), str(bare))  # notes are not cloned
    assert all(c.agent_lines is None for c in GitHistory().commits(bare))
    with pytest.raises(VcsError, match="suspicious"):
        GitHistory().commits(repo, "--output=/tmp/x")


def test_files_and_texts_read_a_tree_without_checking_it_out(repo):
    history = GitHistory()
    assert history.files(repo) == (".mailmap", "src/b.py", "src/c.py", "src/core.py")
    (repo / "src/c.py").write_text("changed on disk only\n")
    texts = history.texts(repo, "HEAD", ["src/c.py", "src/gone.py", "src/b.py"])
    assert texts == {"src/b.py": "B = 2\n", "src/c.py": "C = 1\nD = 2\nE = 3\n"}
    first = history.commits(repo)[0].sha
    assert history.files(repo, first) == ("src/a.py", "src/b.py")
    assert history.texts(repo, first, ["src/b.py"]) == {"src/b.py": "B = 1\n"}
    git(repo, "mv", "src/b.py", "src/b b.py")
    git(repo, "commit", "-qm", "space")
    assert history.texts(repo, "HEAD", ["src/b b.py"]) == {"src/b b.py": "B = 2\n"}
    assert history.texts(repo, "HEAD", []) == {}
