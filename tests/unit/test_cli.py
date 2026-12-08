from pathlib import Path

import pytest
from typer.testing import CliRunner

from ukemi import __version__
from ukemi.cli import EXIT_CONFIG, app, sandbox_image

runner = CliRunner()


def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_missing_configuration_exits_with_code_2(tmp_path):
    result = runner.invoke(app, ["analyze", str(tmp_path)])
    assert result.exit_code == EXIT_CONFIG
    assert "no configuration" in result.output


def test_bad_week_exits_with_code_2(tmp_path):
    config = Path(__file__).parents[1] / "fixtures" / "repos" / "shop" / ".ukemi.yml"
    result = runner.invoke(app, ["analyze", str(tmp_path), "--config", str(config), "--week", "51"])
    assert result.exit_code == EXIT_CONFIG


def test_every_supported_python_has_a_pinned_image():
    for version in ("3.10", "3.11", "3.12", "3.13"):
        assert "@sha256:" in sandbox_image(version)


def test_a_deliberate_exit_code_is_not_an_internal_error():
    import pytest
    import typer

    from ukemi.cli import EXIT_NOTHING, _errors_to_exit_codes

    with pytest.raises(typer.Exit) as raised, _errors_to_exit_codes():
        raise typer.Exit(EXIT_NOTHING)
    assert raised.value.exit_code == EXIT_NOTHING


def test_errors_map_to_their_exit_codes():
    import pytest
    import typer

    from ukemi.cli import EXIT_SECURITY, _errors_to_exit_codes
    from ukemi.domain.errors import SecurityViolationError

    with pytest.raises(typer.Exit) as raised, _errors_to_exit_codes():
        raise SecurityViolationError("public exercise repository")
    assert raised.value.exit_code == EXIT_SECURITY


def test_change_requests_need_their_type_enabled_and_an_ai_key(tmp_path, monkeypatch):
    shop = Path(__file__).parents[1] / "fixtures" / "repos" / "shop" / ".ukemi.yml"
    no_cr = tmp_path / "no-cr.yml"
    no_cr.write_text(
        shop.read_text().replace("types: [change_request, injected_bug]", "types: [injected_bug]")
    )
    result = runner.invoke(
        app, ["try", str(tmp_path), "--config", str(no_cr), "--type", "change_request"]
    )
    assert result.exit_code == EXIT_CONFIG
    assert "exercises.types" in result.output
    monkeypatch.delenv("UKEMI_LLM_API_KEY", raising=False)
    result = runner.invoke(
        app,
        [
            "try",
            str(tmp_path),
            "--config",
            str(shop),
            "--type",
            "change_request",
            "--out",
            str(tmp_path / "out"),
        ],
    )
    assert result.exit_code == EXIT_CONFIG
    assert "UKEMI_LLM_API_KEY" in result.output


def test_the_ai_key_is_removed_from_the_environment_once_read(monkeypatch):
    import os

    from ukemi.cli import _llm
    from ukemi.config import load_config

    shop = Path(__file__).parents[1] / "fixtures" / "repos" / "shop" / ".ukemi.yml"
    monkeypatch.setenv("UKEMI_LLM_API_KEY", "sk-test-key")
    _llm(load_config(shop))
    assert "UKEMI_LLM_API_KEY" not in os.environ


@pytest.mark.parametrize("provider", ["anthropic", "openai_compatible"])
def test_the_configured_ai_timeout_reaches_the_adapter(monkeypatch, provider):
    from ukemi.cli import _llm
    from ukemi.config import load_config

    shop = Path(__file__).parents[1] / "fixtures" / "repos" / "shop" / ".ukemi.yml"
    config = load_config(shop)
    ai = config.ai.model_copy(
        update={
            "provider": provider,
            "base_url": "http://localhost:11434/v1",
            "timeout_seconds": 900,
        }
    )
    seen: dict[str, object] = {}
    adapter = "AnthropicLlm" if provider == "anthropic" else "OpenAICompatibleLlm"
    monkeypatch.setattr(f"ukemi.cli.{adapter}", lambda **kwargs: seen.update(kwargs))
    _llm(config.model_copy(update={"ai": ai}))
    assert seen["timeout_s"] == 900


def test_the_configured_reasoning_effort_reaches_the_adapter(monkeypatch):
    from ukemi.cli import _llm
    from ukemi.config import load_config

    shop = Path(__file__).parents[1] / "fixtures" / "repos" / "shop" / ".ukemi.yml"
    config = load_config(shop)
    ai = config.ai.model_copy(
        update={
            "provider": "openai_compatible",
            "base_url": "http://localhost:11434/v1",
            "reasoning_effort": "none",
        }
    )
    seen: dict[str, object] = {}
    monkeypatch.setattr("ukemi.cli.OpenAICompatibleLlm", lambda **kwargs: seen.update(kwargs))
    _llm(config.model_copy(update={"ai": ai}))
    assert seen["reasoning_effort"] == "none"


def test_keep_ai_io_is_refused_in_ci_and_without_ai(tmp_path, monkeypatch):
    shop = Path(__file__).parents[1] / "fixtures" / "repos" / "shop" / ".ukemi.yml"
    args = ["try", str(tmp_path), "--config", str(shop), "--out", str(tmp_path / "out")]
    monkeypatch.setenv("CI", "true")
    result = runner.invoke(app, [*args, "--type", "change_request", "--keep-ai-io"])
    assert result.exit_code == EXIT_CONFIG
    assert "CI=true" in result.output
    monkeypatch.delenv("CI")
    result = runner.invoke(app, [*args, "--type", "injected_bug", "--keep-ai-io"])
    assert result.exit_code == EXIT_CONFIG
    assert "--type change_request" in result.output
    assert not (tmp_path / "out" / "ai-io").exists()


def test_keep_ai_io_starts_from_an_empty_folder_and_warns(tmp_path, capsys):
    from tests.fakes import ScriptedLlm
    from ukemi.adapters.llm_recorder import RecordingLlm
    from ukemi.cli import _recording

    folder = tmp_path / "ai-io"
    folder.mkdir()
    (folder / "07-P2-v1-answer.json").write_text("{}")
    assert isinstance(_recording(ScriptedLlm([]), folder), RecordingLlm)
    assert list(folder.iterdir()) == []
    assert "hidden tests" in capsys.readouterr().err
