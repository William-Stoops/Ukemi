"""Shared fixtures: fixture repositories turned into git repositories, tool availability."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "repos"
GIT_ENV = {
    "GIT_AUTHOR_NAME": "Dev",
    "GIT_AUTHOR_EMAIL": "dev@example.com",
    "GIT_COMMITTER_NAME": "Dev",
    "GIT_COMMITTER_EMAIL": "dev@example.com",
    "GIT_CONFIG_NOSYSTEM": "1",
    "HOME": "/nonexistent",
    "PATH": "/usr/local/bin:/usr/bin:/bin",
}


def git(repo: Path, *args: str, date: str | None = None) -> str:
    env = dict(GIT_ENV)
    if date:
        env |= {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    result = subprocess.run(
        ["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True
    )
    return result.stdout


def make_repo(source: Path, dest: Path) -> Path:
    """Copy a fixture and commit it in three steps: human, agent, human (dates fixed)."""
    shutil.copytree(source, dest)
    git(dest, "init", "--quiet", "--initial-branch=main")
    git(dest, "add", "pyproject.toml", ".ukemi.yml", "tests")
    git(dest, "commit", "--quiet", "-m", "tests", date="2026-11-01T10:00:00+00:00")
    git(dest, "add", "src/shop/pricing.py", "src/shop/__init__.py")
    git(
        dest,
        "commit",
        "--quiet",
        "-m",
        "pricing",
        "-m",
        "Co-authored-by: Claude <noreply@anthropic.com>",
        date="2026-11-20T10:00:00+00:00",
    )
    git(dest, "add", "--all")
    git(dest, "commit", "--quiet", "-m", "cart and discounts", date="2026-12-01T10:00:00+00:00")
    return dest


@pytest.fixture
def shop_repo(tmp_path: Path) -> Path:
    """The ``shop`` fixture as a git repository with a known history."""
    return make_repo(FIXTURES / "shop", tmp_path / "shop")


def docker_ready() -> bool:
    if shutil.which("docker") is None:
        return False
    probe = subprocess.run(["docker", "info"], capture_output=True, check=False)
    return probe.returncode == 0


@pytest.fixture(scope="session")
def require_docker() -> None:
    if not docker_ready():
        pytest.skip("Docker engine not available")


@pytest.fixture(scope="session")
def require_gitleaks() -> None:
    if shutil.which("gitleaks") is None:
        pytest.skip("gitleaks not installed (scripts/install-gitleaks.sh)")
