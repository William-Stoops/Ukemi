"""Architecture rules (spec 5.1, SEC-07), checked on the source code itself."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).parents[2] / "src" / "ukemi"


def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_import_linter_contracts_hold():
    result = subprocess.run(
        [sys.executable, "-m", "importlinter.cli", "--no-cache"],
        capture_output=True,
        text=True,
        check=False,
        cwd=SRC.parents[1],
    )
    if "No module named" in result.stderr:
        pytest.skip("import-linter is not installed")
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("module", ["validate.py", "judge.py", "generate_change.py"])
def test_generated_and_participant_code_runs_only_through_the_sandbox_port(module):
    """SEC-07: the use cases that run untrusted code cannot reach the runner's test port."""
    imports = imports_of(SRC / "application" / module)
    assert "ukemi.ports.tests" not in imports
    assert not {name for name in imports if name.startswith("ukemi.adapters")}
    assert "subprocess" not in imports


def test_only_the_cli_imports_adapters():
    offenders = [
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if not path.is_relative_to(SRC / "adapters")
        and path.name != "cli.py"
        and any(name.startswith("ukemi.adapters") for name in imports_of(path))
    ]
    assert offenders == []


def test_subprocess_is_used_only_by_the_process_helper():
    users = [
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if "subprocess" in imports_of(path)
    ]
    assert users == ["adapters/_process.py"]
