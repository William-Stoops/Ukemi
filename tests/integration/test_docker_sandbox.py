"""The Docker sandbox: isolation and limits of spec 10.4 (AT-03, AT-12 locally)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from ukemi.cli import _docker_sandbox
from ukemi.domain.models import TestOutcome

pytestmark = [pytest.mark.docker, pytest.mark.slow]

PROJECT = """
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"
[project]
name = "probe"
version = "0"
dependencies = ["pytest>=7"]
[tool.setuptools.packages.find]
where = ["src"]
"""

ISOLATION_TESTS = """
import os
import socket
import pytest

def test_no_network():
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 53), timeout=3)

def test_no_dns():
    with pytest.raises(OSError):
        socket.getaddrinfo("github.com", 443)

def test_source_tree_is_read_only():
    with pytest.raises(OSError):
        open("src/probe/evil.py", "w")

def test_runs_as_unprivileged_user():
    assert os.getuid() == 10001

def test_no_secret_in_environment():
    assert "SHOULDNEVERLEAK" not in repr(dict(os.environ))
    assert not [k for k in os.environ if k.startswith(("UKEMI_", "SIM_", "GITHUB_"))]

def test_tmp_path_is_writable(tmp_path):
    (tmp_path / "x").write_text("ok")

def test_no_docker_socket():
    assert not os.path.exists("/var/run/docker.sock")
"""


@pytest.fixture(scope="module")
def built(require_docker, tmp_path_factory):
    work = tmp_path_factory.mktemp("sandbox")
    tree = work / "tree"
    (tree / "src" / "probe").mkdir(parents=True)
    (tree / "src" / "probe" / "__init__.py").write_text("")
    (tree / "tests").mkdir()
    (tree / "pyproject.toml").write_text(PROJECT)
    sandbox = _docker_sandbox("3.12", work)
    env = sandbox.prepare(tree, ("pip", "install", "-e", "."))
    return sandbox, env, tree, work


def tree_with(built, name, content):
    _, _, tree, work = built
    target = work / name
    shutil.copytree(tree, target)
    (target / "tests" / "test_probe.py").write_text(content)
    return target


def test_isolation(built, monkeypatch):
    monkeypatch.setenv("UKEMI_AGE_PRIVATE_KEY", "AGE-SECRET-KEY-1SHOULDNEVERLEAK")
    sandbox, env, _, _ = built
    tree = tree_with(built, "isolation", ISOLATION_TESTS)
    result = sandbox.run_pytest(tree, env, ["tests"], 120)
    failing = {k: v for k, v in result.outcomes if v is not TestOutcome.PASSED}
    assert not failing
    assert len(result.outcomes) == 7


def test_infinite_loop_times_out(built):
    sandbox, env, _, _ = built
    tree = tree_with(built, "loop", "def test_loop():\n    while True:\n        pass\n")
    result = sandbox.run_pytest(tree, env, ["tests"], 10)
    assert result.timed_out


def test_huge_output_is_capped(built):
    sandbox, env, _, _ = built
    source = "def test_noise():\n    assert False, 'x' * (8 * 1024 * 1024)\n"
    result = sandbox.run_pytest(tree_with(built, "noise", source), env, ["tests"], 120)
    assert result.output_too_large


def test_memory_and_process_limits_contain_the_run(built):
    sandbox, env, _, _ = built
    source = (
        "import os\n\n"
        "def test_memory():\n    blocks = [bytearray(256 * 1024 * 1024) for _ in range(16)]\n\n"
        "def test_fork_bomb():\n"
        "    for _ in range(1000):\n"
        "        try:\n            pid = os.fork()\n        except OSError:\n            break\n"
        "        if pid == 0:\n            os._exit(0)\n"
    )
    result = sandbox.run_pytest(tree_with(built, "limits", source), env, ["tests"], 120)
    outcomes = result.as_dict()
    assert outcomes.get("tests/test_probe.py::test_memory") is not TestOutcome.PASSED


def test_cleanup_leaves_no_container(built):
    import subprocess

    # A run killed on its timeout is the one whose container --rm no longer removes in step:
    # listing right after it is what failed on a slow CI host (run 48769849420).
    sandbox, env, _, _ = built
    tree = tree_with(built, "cleanup", "def test_loop():\n    while True:\n        pass\n")
    assert sandbox.run_pytest(tree, env, ["tests"], 5).timed_out
    names = subprocess.run(
        ["docker", "ps", "--all", "--format", "{{.Names}}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "ukemi-run-" not in names
    assert Path(built[3]).exists()
