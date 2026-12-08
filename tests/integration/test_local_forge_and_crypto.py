from datetime import UTC, datetime

import pytest

from ukemi.adapters.age_crypto import AgeCrypto
from ukemi.adapters.jsonl_store import JsonlStore
from ukemi.adapters.local_forge import LocalForge
from ukemi.domain.errors import ConfigError, ForgeError, SecurityViolationError


class FixedClock:
    def __init__(self, now):
        self.value = now

    def now(self):
        return self.value


@pytest.mark.git
def test_local_forge_branches_issues_and_pulls(tmp_path):
    clock = FixedClock(datetime(2026, 12, 14, 6, 20, tzinfo=UTC))
    forge = LocalForge(tmp_path / "forge", clock)
    tree = tmp_path / "tree"
    (tree / "src").mkdir(parents=True)
    (tree / "src" / "a.py").write_text("x = 1\n")
    published = forge.publish_tree("exercise/2026-W51-a1b2", tree, "publish")
    assert forge.is_private()
    with pytest.raises(ForgeError, match="already exists"):
        forge.publish_tree("exercise/2026-W51-a1b2", tree, "again")
    forge.create_branch("answer/2026-W51-a1b2/ada", "exercise/2026-W51-a1b2")
    clock.value = datetime(2026, 12, 14, 7, 0, tzinfo=UTC)
    start = forge.add_empty_commit("answer/2026-W51-a1b2/ada", "ukemi: start 2026-W51-a1b2 ada")
    assert start.committed_at == clock.value
    found = forge.bot_commit("answer/2026-W51-a1b2/ada", "ukemi: start 2026-W51-a1b2 ada")
    assert found is not None
    assert found.sha == start.sha
    (tree / "src" / "a.py").write_text("x = 2\n")
    forge.commit_tree("answer/2026-W51-a1b2/ada", tree, "solve", "ada")
    assert forge.bot_commit("answer/2026-W51-a1b2/ada", "other") is None
    pull = forge.open_pull_request("answer/2026-W51-a1b2/ada", "exercise/2026-W51-a1b2", "ada")
    assert pull.base_sha == published.sha
    issue = forge.open_issue("title", "body", ["ukemi-exercise"])
    forge.comment(issue, "hello")
    forge.comment(pull.number, "verdict")
    assert forge.comments(issue) == ("hello",)
    assert forge.comments(pull.number) == ("verdict",)
    with pytest.raises(ForgeError):
        forge.comment(999, "nobody")
    with pytest.raises(ForgeError, match="invalid branch"):
        forge.branch("bad..name")
    forge.delete_branch("answer/2026-W51-a1b2/ada")
    assert forge.branch("answer/2026-W51-a1b2/ada") is None
    export = tmp_path / "export"
    forge.export_branch("exercise/2026-W51-a1b2", export)
    assert (export / "src" / "a.py").read_text() == "x = 1\n"


def test_age_round_trip_and_errors():
    crypto = AgeCrypto()
    keys = crypto.generate()
    assert keys.public.startswith("age1")
    assert keys.secret not in repr(keys)
    sealed = crypto.seal(b"hidden", keys.public)
    assert b"hidden" not in sealed
    assert crypto.unseal(sealed, keys.secret) == b"hidden"
    with pytest.raises(SecurityViolationError):
        crypto.unseal(sealed, crypto.generate().secret)
    with pytest.raises(ConfigError):
        crypto.seal(b"x", "age1notakey")
    with pytest.raises(ConfigError):
        crypto.unseal(sealed, "AGE-SECRET-KEY-1NOPE")


def test_jsonl_store(tmp_path):
    store = JsonlStore(tmp_path / "results" / "results.jsonl")
    assert store.read_all() == ()
    store.append('{"a": 1}')
    store.append('{"b": 2}')
    assert store.read_all() == ('{"a": 1}', '{"b": 2}')
    with pytest.raises(ValueError, match="one line"):
        store.append("a\nb")
