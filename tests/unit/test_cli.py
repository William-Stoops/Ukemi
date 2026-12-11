from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.fakes import ServedModels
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
    monkeypatch.setenv("UKEMI_LLM_API_KEY", "sk-test-key")  # Anthropic's API needs one
    adapter = "AnthropicLlm" if provider == "anthropic" else "OpenAICompatibleLlm"
    monkeypatch.setattr(f"ukemi.cli.{adapter}", lambda **kwargs: seen.update(kwargs))
    monkeypatch.setattr("ukemi.cli.OpenAICompatibleModels", lambda **_: ServedModels(ai.model))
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
    served = ServedModels(ai.model)
    monkeypatch.setattr("ukemi.cli.OpenAICompatibleModels", lambda **_: served)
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


def drill_secrets(**changes):
    from ukemi.cli import _DrillSecrets

    fields = {
        "exercise_id": "2026-W51-a1b2",
        "self_test_login": "operator",
        "identity": "AGE-SECRET-KEY-1TEST",
        "salt": "ab" * 32,
    }
    return _DrillSecrets(**(fields | changes))


def test_a_drill_needs_what_try_drill_kept(tmp_path):
    patch = tmp_path / "fix.patch"
    patch.write_text("")
    args = ["drill", "submit", str(tmp_path), "--login", "alice", "--patch", str(patch)]
    result = runner.invoke(app, args)
    assert result.exit_code == EXIT_CONFIG
    assert "ukemi drill new" in result.output


def test_drill_secrets_are_written_owner_only_and_refused_once_shared(tmp_path):
    from ukemi.cli import DRILL_SECRETS, EXIT_SECURITY, _save_drill_secrets

    (tmp_path / "forge").mkdir()
    (tmp_path / "forge" / "forge.json").write_text("{}")
    path = tmp_path / DRILL_SECRETS
    path.write_text("left by an earlier run")
    path.chmod(0o644)
    _save_drill_secrets(tmp_path, drill_secrets())
    assert path.stat().st_mode & 0o777 == 0o600
    assert '"exercise_id": "2026-W51-a1b2"' in path.read_text()
    path.chmod(0o640)
    result = runner.invoke(app, ["drill", "start", str(tmp_path), "--login", "alice"])
    assert result.exit_code == EXIT_SECURITY
    assert "chmod 600" in result.output


def test_drill_secrets_never_show_in_their_repr():
    shown = repr(drill_secrets())
    assert "AGE-SECRET-KEY" not in shown
    assert "abab" not in shown


@pytest.mark.parametrize("login", ["operator", "-alice", "al ice", "a" * 40])
def test_a_participant_is_neither_the_self_test_nor_an_invalid_login(login):
    from ukemi.cli import _participant
    from ukemi.domain.errors import ConfigError

    with pytest.raises(ConfigError):
        _participant(login, drill_secrets())
    assert _participant("alice-b", drill_secrets()) == "alice-b"


def test_declared_times_need_each_other_and_a_time_zone():
    from datetime import UTC, datetime

    from ukemi.cli import _declared
    from ukemi.domain.errors import ConfigError

    assert _declared(None, None) is None
    reflog = "9f43d9f HEAD@{2026-12-10T20:56:54+00:00}: clone: from /tmp/carol.bundle"
    declared = _declared(reflog, "2026-12-10T21:40:00Z")
    assert declared is not None
    assert declared.opened_at == datetime(2026, 12, 10, 20, 56, 54, tzinfo=UTC)
    assert declared.submitted_at == datetime(2026, 12, 10, 21, 40, tzinfo=UTC)
    for opened, submitted, message in (
        ("2026-12-10T20:56:54Z", None, "go together"),
        ("2026-12-10T20:56:54", "2026-12-10T21:40:00Z", "time zone"),
        ("yesterday", "2026-12-10T21:40:00Z", "ISO 8601"),
    ):
        with pytest.raises(ConfigError, match=message):
            _declared(opened, submitted)


def test_an_answer_file_comes_alone(tmp_path):
    answer = tmp_path / "carol-reponse.zip"
    answer.write_bytes(b"")
    args = ["drill", "submit", str(tmp_path), "--answer", str(answer), "--login", "carol"]
    result = runner.invoke(app, args)
    assert result.exit_code == EXIT_CONFIG
    assert "give it alone" in result.output


def test_the_key_is_ukemi_s_variable_or_the_provider_s_and_both_leave_the_environment(
    monkeypatch,
):
    import os

    from ukemi.cli import _api_key

    monkeypatch.setenv("OPENAI_API_KEY", "sk-provider")
    assert _api_key(("UKEMI_LLM_API_KEY", "OPENAI_API_KEY")) == "sk-provider"
    monkeypatch.setenv("UKEMI_LLM_API_KEY", "sk-ukemi")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-provider")
    assert _api_key(("UKEMI_LLM_API_KEY", "OPENAI_API_KEY")) == "sk-ukemi"
    assert "OPENAI_API_KEY" not in os.environ
    assert "UKEMI_LLM_API_KEY" not in os.environ


@pytest.mark.parametrize(
    ("given", "message"),
    [
        (" , ", "no participant"),
        ("alice,-bob", "invalid login"),
        ("alice,operator", "self-test"),
        ("alice,Alice", "twice"),
    ],
)
def test_drill_new_checks_its_participants_before_generating(given, message):
    from ukemi.cli import _logins
    from ukemi.domain.errors import ConfigError

    with pytest.raises(ConfigError, match=message):
        _logins(given)
    assert _logins(" alice, bob-2 ") == ("alice", "bob-2")


def draw(difficulty, cost, outcome="passed", published=True):
    """What `_try` returns for one draw of `drill new`, reduced to what the command reads."""
    from types import SimpleNamespace

    from ukemi.domain.models import Difficulty, VerdictOutcome

    exercise = SimpleNamespace(
        id=f"2026-W51-{difficulty}",
        type="change_request",
        difficulty=Difficulty(difficulty),
        title="Raise the cap",
    )
    return SimpleNamespace(
        publication=SimpleNamespace(exercise=exercise) if published else None,
        evaluation=SimpleNamespace(record=SimpleNamespace(outcome=VerdictOutcome(outcome)))
        if published
        else None,
        report=SimpleNamespace(total_cost_eur=cost),
        reason=None if published else "generate: no valid change request after 3 candidates",
    )


@pytest.fixture
def draws(monkeypatch):
    """Replace generation with scripted draws; each one leaves a drill key, as publishing does."""
    from ukemi import cli

    script, runs = [], []

    def fake_try(run, work):
        runs.append(run)
        run.out.mkdir(parents=True, exist_ok=True)
        (run.out / cli.DRILL_SECRETS).write_text("{}")
        return script.pop(0)

    monkeypatch.setattr(cli, "_try", fake_try)
    return script, runs


def test_drill_new_draws_again_until_the_difficulty_and_shows_the_total_cost(tmp_path, draws):
    script, runs = draws
    script += [draw("easy", 0.0312), draw("medium", 0.0451)]
    new = ["drill", "new", str(tmp_path), "--out", str(tmp_path / "d"), "--run-index", "4"]
    result = runner.invoke(app, [*new, "--difficulty", "medium"])
    assert result.exit_code == 0, result.output
    assert "draw 1 of 3: easy, not medium (EUR 0.0312)" in result.output
    assert "draw 2 of 3: medium exercise 2026-W51-medium (EUR 0.0451)" in result.output
    assert "AI cost of the 2 draws: EUR 0.0763" in result.output
    assert [(run.run_index, run.difficulty) for run in runs] == [(4, "medium"), (5, "medium")]


def test_drill_new_stops_at_its_draw_cap_and_keeps_nothing(tmp_path, draws):
    from ukemi.cli import DRILL_SECRETS, EXIT_NOTHING

    script, _ = draws
    script += [
        draw("easy", 0.03),
        draw("hard", 0.05, "failed"),
        draw("easy", 0.02, published=False),
    ]
    out = tmp_path / "d"
    result = runner.invoke(
        app, ["drill", "new", str(tmp_path), "--out", str(out), "--difficulty", "medium"]
    )
    assert result.exit_code == EXIT_NOTHING
    assert "draw 2 of 3: its reference change is failed (EUR 0.0500)" in result.output
    assert "draw 3 of 3: nothing published, generate: no valid" in result.output
    assert "AI cost of the 3 draws: EUR 0.1000" in result.output
    assert "no exercise kept" in result.output
    assert not (out / ".ukemi" / DRILL_SECRETS).exists()  # drill send finds no exercise to send


def test_drill_new_draws_once_without_a_difficulty(tmp_path, draws):
    script, runs = draws
    script.append(draw("hard", 0.04))
    result = runner.invoke(app, ["drill", "new", str(tmp_path), "--out", str(tmp_path / "d")])
    assert result.exit_code == 0, result.output
    assert "exercise 2026-W51-hard (change_request, hard)" in result.output
    assert "draw 1" not in result.output
    assert "AI cost" not in result.output
    assert len(runs) == 1


def test_an_injected_bug_is_always_easy(tmp_path, draws):
    _, runs = draws
    new = ["drill", "new", str(tmp_path), "--type", "injected_bug", "--difficulty", "medium"]
    result = runner.invoke(app, [*new, "--out", str(tmp_path / "d")])
    assert result.exit_code == EXIT_CONFIG
    assert "always easy" in result.output
    assert runs == []


def test_drill_send_sends_nothing_of_another_difficulty(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from ukemi import cli
    from ukemi.domain.models import Difficulty

    sent = []
    exercise = SimpleNamespace(difficulty=Difficulty.EASY)
    drill = SimpleNamespace(exercise=lambda _id: exercise)
    opened = (drill, SimpleNamespace(exercise_id="x"))
    monkeypatch.setattr(cli, "_open_drill", lambda _out, _work, **_: opened)
    monkeypatch.setattr(cli, "_send", lambda _out, _work, logins: sent.append(logins))
    send = ["drill", "send", str(tmp_path), "--for", "erin", "--difficulty"]
    result = runner.invoke(app, [*send, "medium"])
    assert result.exit_code == EXIT_CONFIG
    assert "is easy, not medium" in result.output
    assert sent == []
    assert runner.invoke(app, [*send, "easy"]).exit_code == 0
    assert sent == [("erin",)]
