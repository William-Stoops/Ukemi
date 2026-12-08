from pathlib import Path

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
