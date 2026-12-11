"""``ukemi init``: what it reads in a repository and the ``.ukemi.yml`` it writes."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from ukemi.application.init import Found, detect, provider_value, render
from ukemi.cli import EXIT_CONFIG, app
from ukemi.config import parse_config
from ukemi.domain.errors import ConfigError
from ukemi.ports.host import ToolStatus

PYPROJECT = """
[project]
name = "shop"
version = "1"
requires-python = "{python}"
[project.optional-dependencies]
{extra} = ["pytest"]
"""


def repo(tmp_path, *, python=">=3.10", extra="test", layout="src"):
    root = tmp_path / "repo"
    package = root / ("src/shop" if layout == "src" else "shop")
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (root / "tests").mkdir()
    (root / "docs").mkdir()
    (root / "pyproject.toml").write_text(PYPROJECT.format(python=python, extra=extra))
    return root


def test_a_src_layout_with_a_test_extra(tmp_path):
    found = detect(repo(tmp_path), "3.12")
    assert found.python == Found("3.13", "the newest version requires-python '>=3.10' allows")
    assert (found.sources.value, found.tests.value) == (("src",), ("tests",))
    assert found.install.value == 'pip install -e ".[test]"'


@pytest.mark.parametrize(
    ("python", "expected"),
    [(">=3.10,<3.12", "3.11"), ("~=3.10.4", "3.10"), ("==3.12.*", "3.12"), (">=3.9", "3.13")],
)
def test_the_newest_python_requires_python_allows(tmp_path, python, expected):
    assert detect(repo(tmp_path, python=python), "3.12").python.value == expected


def test_a_pinned_python_and_packages_at_the_root(tmp_path):
    root = repo(tmp_path, layout="flat", extra="dev")
    (root / ".python-version").write_text("3.11.9\n")
    found = detect(root, "3.12")
    assert found.python == Found("3.11", ".python-version")
    assert found.sources.value == ("shop",)  # docs/ and tests/ are not sources
    assert found.install.value == 'pip install -e ".[dev]"'


def test_requirements_files_when_there_is_no_test_extra(tmp_path):
    root = repo(tmp_path, extra="docs")
    (root / "requirements-dev.txt").write_text("pytest\n")
    assert detect(root, "3.12").install.value == "pip install -e . -r requirements-dev.txt"
    (root / "requirements-dev.txt").unlink()
    assert detect(root, "3.12").install.value == "pip install -e . pytest"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda root: (root / ".python-version").write_text("3.8\n"), "3.10 to 3.13"),
        (lambda root: (root / "tests").rmdir(), "no tests/"),
        (lambda root: (root / "pyproject.toml").unlink(), "editable install"),
    ],
)
def test_what_init_cannot_guess_is_said(tmp_path, change, message):
    root = repo(tmp_path)
    change(root)
    with pytest.raises(ConfigError, match=message):
        detect(root, "3.12")
    with pytest.raises(ConfigError, match="fits none"):
        detect(repo(tmp_path / "old", python="<3.10"), "3.12")


def test_the_provider_is_a_catalog_name_or_a_server_url():
    assert provider_value(" openai ") == "openai"
    assert provider_value("http://localhost:11434/v1") == {"url": "http://localhost:11434/v1"}
    with pytest.raises(ConfigError, match="anthropic, openai"):
        provider_value("gpt-6-luna")  # a model is not a provider


@pytest.mark.parametrize("provider", ["openai", {"url": "https://llm.internal/v1"}])
def test_the_file_written_loads_as_it_is(tmp_path, provider):
    text = render(detect(repo(tmp_path), "3.12"), provider, "2026-12-10")
    config = parse_config(text)
    assert (config.python, config.install, config.sources) == (
        "3.13",
        'pip install -e ".[test]"',
        ("src",),
    )
    assert "gpt-6" not in text  # no model in the client's file


class Tools:
    def __init__(self, *, ready=True):
        self.ready = ready

    def check(self):
        return (
            ToolStatus("Docker", ready=self.ready, detail="29.1" if self.ready else "start it"),
        )


def test_init_asks_the_provider_only_and_never_overwrites(tmp_path, monkeypatch):
    root = repo(tmp_path)
    monkeypatch.setattr("ukemi.cli.LocalHostTools", lambda _gitleaks: Tools())
    result = CliRunner().invoke(app, ["init", str(root)], input="\nopenai\n")
    assert result.exit_code == 0, result.output
    assert result.output.count("AI provider:") == 2  # an empty answer is asked again
    assert "ai: openai" in (root / ".ukemi.yml").read_text()
    assert "OPENAI_API_KEY" in result.output
    again = CliRunner().invoke(app, ["init", str(root), "--ai", "openai"])
    assert again.exit_code == EXIT_CONFIG
    assert "--force" in again.output


def test_init_writes_the_file_but_says_when_a_tool_is_missing(tmp_path, monkeypatch):
    root = repo(tmp_path)
    monkeypatch.setattr("ukemi.cli.LocalHostTools", lambda _gitleaks: Tools(ready=False))
    result = CliRunner().invoke(app, ["init", str(root), "--ai", "http://localhost:11434/v1"])
    assert result.exit_code == EXIT_CONFIG
    assert "MISSING Docker: start it" in result.output
    assert "{url: 'http://localhost:11434/v1'}" in (root / ".ukemi.yml").read_text()
