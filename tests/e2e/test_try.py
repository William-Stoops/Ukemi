"""``ukemi try`` end to end on the shop fixture (the M0 gate on a synthetic repository)."""

from __future__ import annotations

import json
import logging

import pytest
from typer.testing import CliRunner

from tests.conftest import git
from ukemi.cli import app

pytestmark = [pytest.mark.git, pytest.mark.slow]
CANARY = "CANARY_HIDDEN_4e1b"


def run_try(repo, out, *extra):
    result = CliRunner().invoke(
        app, ["try", str(repo), "--out", str(out), "--week", "2026-W51", *extra]
    )
    return result


def plant_canaries(repo):
    """Give every assertion a message no output may ever contain."""
    for path in (repo / "tests").glob("test_*.py"):
        text = path.read_text().replace("    assert ", "    assert __import__('os') and ")
        lines = [
            f"{line}, '{CANARY}'"
            if line.strip().startswith("assert ") and "raises" not in line
            else line
            for line in text.splitlines()
        ]
        path.write_text("\n".join(lines) + "\n")
    git(repo, "commit", "-qam", "canaries")


def test_reference_passes_and_nothing_leaks(shop_repo, tmp_path, caplog):
    plant_canaries(shop_repo)
    caplog.set_level(logging.DEBUG)
    out = tmp_path / "out"
    result = run_try(shop_repo, out, "--unsafe")
    assert result.exit_code == 0, result.output
    verdict = json.loads((out / "verdict.json").read_text())
    assert verdict["outcome"] == "passed"
    assert verdict["type"] == "injected_bug"
    assert json.loads((out / "run-report.json").read_text())["outcome"] == "published"
    leaks = [
        result.output,
        caplog.text,
        (out / "run-report.json").read_text(),
        (out / "analysis.json").read_text(),
        (out / "verdict.json").read_text(),
        (out / "forge" / "forge.json").read_text(),
        (out / "forge" / "results.jsonl").read_text(),
    ]
    assert not [text for text in leaks if CANARY in text]


def test_a_wrong_submission_fails_and_a_test_edit_is_refused(shop_repo, tmp_path):
    patch = tmp_path / "noop.patch"
    patch.write_text("--- /dev/null\n+++ b/src/shop/notes.py\n@@ -0,0 +1 @@\n+NOTE = 1\n")
    result = run_try(shop_repo, tmp_path / "wrong", "--unsafe", "--submission", str(patch))
    assert result.exit_code == 0, result.output
    assert json.loads((tmp_path / "wrong" / "verdict.json").read_text())["outcome"] == "failed"
    cheat = tmp_path / "cheat.patch"
    cheat.write_text(
        "--- /dev/null\n+++ b/tests/conftest.py\n@@ -0,0 +1 @@\n+collect_ignore = ['.']\n"
    )
    result = run_try(shop_repo, tmp_path / "cheat", "--unsafe", "--submission", str(cheat))
    verdict = json.loads((tmp_path / "cheat" / "verdict.json").read_text())
    assert (verdict["outcome"], verdict["reason"]) == ("not_judged", "forbidden_file")


@pytest.mark.docker
def test_full_cycle_in_the_docker_sandbox(shop_repo, tmp_path, require_docker):
    out = tmp_path / "docker"
    result = run_try(shop_repo, out)
    assert result.exit_code == 0, result.output
    assert json.loads((out / "verdict.json").read_text())["outcome"] == "passed"
