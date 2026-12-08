from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.conftest import git
from ukemi.adapters.git_cli import GitCli
from ukemi.domain.errors import VcsError
from ukemi.domain.models import ChangeStatus

pytestmark = pytest.mark.git


def test_head_and_history(shop_repo):
    vcs = GitCli()
    head = vcs.head(shop_repo)
    assert head.committed_at == datetime(2026, 12, 1, 10, tzinfo=UTC)
    history = vcs.history(shop_repo, head.sha, datetime(2026, 11, 10, tzinfo=UTC))
    assert [len(c.paths) > 0 for c in history] == [True, True]
    agent = [c for c in history if c.co_authors]
    assert agent[0].co_authors == ("Claude <noreply@anthropic.com>",)
    assert "src/shop/pricing.py" in agent[0].paths


def test_blame_and_co_authors(shop_repo):
    vcs = GitCli()
    head = vcs.head(shop_repo)
    shas = vcs.blame(shop_repo, head.sha, "src/shop/pricing.py")
    lines = (shop_repo / "src/shop/pricing.py").read_text().count("\n")
    assert len(shas) == lines
    trailers = vcs.co_authors(shop_repo, set(shas))
    assert all(values == ("Claude <noreply@anthropic.com>",) for values in trailers.values())
    assert vcs.co_authors(shop_repo, set()) == {}


def test_export_ignores_export_ignore_and_drops_symlinks(shop_repo, tmp_path):
    (shop_repo / ".gitattributes").write_text("tests export-ignore\n")
    (shop_repo / "link.py").symlink_to("/etc/passwd")
    git(shop_repo, "add", "--all")
    git(shop_repo, "commit", "-qm", "attrs")
    vcs = GitCli()
    dest = tmp_path / "export"
    vcs.export_tree(shop_repo, vcs.head(shop_repo).sha, dest)
    assert (dest / "tests" / "test_cart.py").is_file()
    assert not (dest / "link.py").exists()
    assert not (dest / ".git").exists()
    with pytest.raises(VcsError, match="not empty"):
        vcs.export_tree(shop_repo, "HEAD", dest)


def test_changed_paths_and_read_file(shop_repo):
    vcs = GitCli()
    base = vcs.head(shop_repo).sha
    (shop_repo / "src/shop/cart.py").write_text("x = 1\n")
    (shop_repo / "src/shop/discounts.py").unlink()
    (shop_repo / "src/shop/new.py").write_text("y = 2\n")
    git(shop_repo, "mv", "src/shop/pricing.py", "src/shop/prices.py")
    git(shop_repo, "add", "--all")
    git(shop_repo, "commit", "-qm", "change")
    head = vcs.head(shop_repo).sha
    changes = {(c.path, c.status) for c in vcs.changed_paths(shop_repo, base, head)}
    assert changes == {
        ("src/shop/cart.py", ChangeStatus.MODIFIED),
        ("src/shop/discounts.py", ChangeStatus.DELETED),
        ("src/shop/new.py", ChangeStatus.ADDED),
        ("src/shop/pricing.py", ChangeStatus.DELETED),
        ("src/shop/prices.py", ChangeStatus.ADDED),
    }
    assert vcs.read_file(shop_repo, head, "src/shop/new.py") == b"y = 2\n"
    assert vcs.read_file(shop_repo, head, "src/shop/discounts.py") is None
    with pytest.raises(VcsError):
        vcs.read_file(shop_repo, head, "../etc/passwd")


def test_suspicious_revisions_are_refused(shop_repo):
    with pytest.raises(VcsError, match="suspicious"):
        GitCli().head(shop_repo, "--output=/tmp/x")


def test_origin_slug(shop_repo):
    vcs = GitCli()
    assert vcs.origin_slug(shop_repo) is None
    git(shop_repo, "remote", "add", "origin", "git@github.com:acme/billing.git")
    assert vcs.origin_slug(shop_repo) == "acme/billing"


def test_apply_patch_in_a_plain_directory(tmp_path):
    (tmp_path / "work").mkdir()
    target = tmp_path / "work" / "a.py"
    target.write_text("x = 1\n")
    GitCli().apply_patch(tmp_path / "work", "--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n")
    assert target.read_text() == "x = 2\n"


def test_apply_patch_refuses_escaping_paths(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    patch = "--- /dev/null\n+++ b/../escape.py\n@@ -0,0 +1 @@\n+x = 1\n"
    with pytest.raises(VcsError):
        GitCli().apply_patch(work, patch)
    assert not (tmp_path / "escape.py").exists()


def test_missing_repository_raises(tmp_path: Path):
    with pytest.raises(VcsError):
        GitCli().head(tmp_path)


def test_edits_produce_a_diff_that_git_applies(tmp_path):
    from ukemi.domain.change_request import Edit, apply_edits

    work = tmp_path / "work"
    (work / "src").mkdir(parents=True)
    (work / "src" / "a.py").write_text("LIMIT = 2\n")
    diff = apply_edits(
        {"src/a.py": "LIMIT = 2\n", "src/b.py": None},
        [Edit("src/a.py", "LIMIT = 2", "LIMIT = 3"), Edit("src/b.py", "", "X = 1\n")],
    )
    GitCli().apply_patch(work, diff)
    assert (work / "src" / "a.py").read_text() == "LIMIT = 3\n"
    assert (work / "src" / "b.py").read_text() == "X = 1\n"
