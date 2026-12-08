"""The gitleaks adapter, and why a scanned repository cannot weaken it (SEC-08, SEC-09)."""

from __future__ import annotations

import pyrage
import pytest

from ukemi.adapters.gitleaks import GitleaksScanner
from ukemi.domain.errors import ConfigError

pytestmark = pytest.mark.usefixtures("require_gitleaks")


def fresh_secret() -> str:
    return str(pyrage.x25519.Identity.generate())


def test_text_scan_finds_a_secret_and_never_returns_it():
    secret = fresh_secret()
    findings = GitleaksScanner().scan_text(f"config = '{secret}'\n")
    assert [f.rule for f in findings] == ["age-secret-key"]
    assert secret not in repr(findings)
    assert GitleaksScanner().scan_text("nothing to see\n") == ()


def test_tree_scan_reports_relative_paths(tmp_path):
    (tmp_path / "src" / "app").mkdir(parents=True)
    (tmp_path / "src" / "app" / "settings.py").write_text(f"KEY = '{fresh_secret()}'\n")
    (tmp_path / "src" / "app" / "ok.py").write_text("x = 1\n")
    findings = GitleaksScanner().scan_tree(tmp_path)
    assert [(f.path, f.line) for f in findings] == [("src/app/settings.py", 1)]


def test_age_recipients_are_not_secrets(tmp_path):
    recipient = str(pyrage.x25519.Identity.generate().to_public())
    (tmp_path / "cfg.py").write_text(f"public_key = '{recipient}'\n")
    assert GitleaksScanner().scan_tree(tmp_path) == ()


def test_the_scanned_repository_cannot_switch_the_scan_off(tmp_path):
    (tmp_path / ".gitleaks.toml").write_text(
        "[[allowlists]]\ndescription = 'everything'\npaths = ['''.*''']\n"
    )
    (tmp_path / ".gitleaksignore").write_text("settings.py:age-secret-key:1\n")
    (tmp_path / "settings.py").write_text(f"KEY = '{fresh_secret()}'  # gitleaks:allow\n")
    findings = GitleaksScanner().scan_tree(tmp_path)
    assert [f.path for f in findings] == ["settings.py"]


def test_a_missing_binary_is_a_configuration_error(tmp_path):
    with pytest.raises(ConfigError, match="gitleaks is not installed"):
        GitleaksScanner(str(tmp_path / "no-gitleaks")).scan_text("x")
