from pathlib import Path

import pytest

from ukemi.config import load_config, parse_config, pytest_arguments
from ukemi.domain.errors import ConfigError
from ukemi.domain.models import ExerciseType

FIXTURE = Path(__file__).parents[1] / "fixtures" / "repos" / "shop" / ".ukemi.yml"
RECIPIENT = "age1jczdyyerzrcnwqrht3lwprgu9nj2h2q5ce27w7wy3yj75vwhmstq54v365"
MINIMAL = f"""
version: 1
python: "3.12"
install: pip install -e ".[test]"
sources: [src]
exercise_repository: acme/billing-exercises
seal: {{public_key: "{RECIPIENT}"}}
ai: {{provider: anthropic, model: m, price_eur_per_mtok: {{input: 3, output: 15}}}}
"""


def test_fixture_config_loads():
    config = load_config(FIXTURE)
    assert config.python == "3.12"
    assert ExerciseType.INJECTED_BUG in config.exercises.types
    assert config.install_argv == ("pip", "install", "-e", ".[test]")
    assert config.pytest_args == ("-q",)


def test_defaults_of_spec_section_6_4():
    config = parse_config(MINIMAL)
    assert config.tests.command == "pytest -q"
    assert config.tests.paths == ("tests",)
    assert config.tests.timeout_minutes == 10
    assert config.exercises.types == (ExerciseType.CHANGE_REQUEST,)
    assert (config.exercises.target_minutes, config.exercises.max_attempts) == (30, 2)
    assert (config.exercises.open_days, config.exercises.module_cooldown_weeks) == (7, 4)
    assert config.generation.max_candidates == 5
    assert config.ai.budget_eur == 1.0
    assert config.privacy.min_group_size == 3
    assert "Claude" in config.known_agents


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ("surprise: 1", "surprise"),
        ("critical_paths: ['src/[x']", "critical_paths"),
        ("privacy: {min_group_size: 2}", "min_group_size"),
        ("tests: {command: 'nose2'}", "tests"),
        ("exclude: ['src/[x']", "exclude"),
        ("not_critical: ['src/[x']", "not_critical"),
        ("areas: [{name: Ledger, paths: []}]", "paths"),
        ("areas: [{name: Ledger, paths: ['src/[x']}]", "paths"),
        ("areas: [{name: '  ', paths: [src/**]}]", "name"),
        ("areas: [{name: Ledger, paths: [src/**], critical: true}]", "critical"),
        ("areas: [{name: Ledger, paths: [a/**]}, {name: ledger, paths: [b/**]}]", "used twice"),
    ],
)
def test_invalid_values_are_rejected(extra, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(MINIMAL + extra + "\n")


def test_areas_and_dismissed_suggestions_are_optional():
    config = parse_config(MINIMAL)
    assert (config.areas, config.not_critical) == ((), ())
    config = parse_config(
        MINIMAL + "not_critical: ['src/reporting/**']\nareas:\n"
        "  - {name: Order routing, paths: ['src/desk/routing/**']}\n"
        "  - {name: Risk checks, paths: ['src/desk/risk/**', 'src/desk/limits.py']}\n"
    )
    assert config.not_critical == ("src/reporting/**",)
    assert [(area.name, area.paths) for area in config.areas] == [
        ("Order routing", ("src/desk/routing/**",)),
        ("Risk checks", ("src/desk/risk/**", "src/desk/limits.py")),
    ]


def test_sources_cannot_escape_the_repository():
    with pytest.raises(ConfigError, match="sources"):
        parse_config(MINIMAL.replace("sources: [src]", "sources: ['../outside']"))


def test_openai_compatible_needs_a_base_url():
    text = MINIMAL.replace("provider: anthropic", "provider: openai_compatible")
    with pytest.raises(ConfigError, match="base_url"):
        parse_config(text)


def test_ai_calls_time_out_after_120_seconds_unless_configured():
    assert parse_config(MINIMAL).ai.timeout_seconds == 120
    slow = MINIMAL.replace("model: m,", "model: m, timeout_seconds: 900,")
    assert parse_config(slow).ai.timeout_seconds == 900


@pytest.mark.parametrize("seconds", [9, 1801])
def test_ai_timeout_is_bounded(seconds):
    text = MINIMAL.replace("model: m,", f"model: m, timeout_seconds: {seconds},")
    with pytest.raises(ConfigError, match="timeout_seconds"):
        parse_config(text)


def test_reasoning_effort_is_unset_by_default_and_only_for_compatible_endpoints():
    assert parse_config(MINIMAL).ai.reasoning_effort is None
    local = MINIMAL.replace(
        "provider: anthropic,",
        "provider: openai_compatible, base_url: 'http://localhost:11434/v1', "
        "reasoning_effort: none,",
    )
    assert parse_config(local).ai.reasoning_effort == "none"
    with pytest.raises(ConfigError, match="reasoning_effort"):
        parse_config(MINIMAL.replace("model: m,", "model: m, reasoning_effort: none,"))
    with pytest.raises(ConfigError, match="reasoning_effort"):
        parse_config(local.replace("reasoning_effort: none", "reasoning_effort: extreme"))


def test_output_ceilings_are_raised_when_the_model_reasons():
    # A reasoning model spends its output tokens on reasoning first (Q-31).
    assert parse_config(MINIMAL).ai.output_floor == 0
    local = MINIMAL.replace(
        "provider: anthropic,",
        "provider: openai_compatible, base_url: 'https://api.openai.com/v1', ",
    )
    assert (
        parse_config(
            local.replace("model: m,", "model: m, reasoning_effort: none,")
        ).ai.output_floor
        == 0
    )
    assert (
        parse_config(local.replace("model: m,", "model: m, reasoning_effort: low,")).ai.output_floor
        == 25_000
    )
    explicit = local.replace(
        "model: m,", "model: m, reasoning_effort: low, min_output_tokens: 40000,"
    )
    assert parse_config(explicit).ai.output_floor == 40_000
    claude = MINIMAL.replace("model: m,", "model: m, min_output_tokens: 32000,")
    assert parse_config(claude).ai.output_floor == 32_000


@pytest.mark.parametrize("tokens", [999, 128_001])
def test_min_output_tokens_is_bounded(tokens):
    with pytest.raises(ConfigError, match="min_output_tokens"):
        parse_config(MINIMAL.replace("model: m,", f"model: m, min_output_tokens: {tokens},"))


def test_unsupported_python_is_rejected():
    with pytest.raises(ConfigError, match="python"):
        parse_config(MINIMAL.replace('"3.12"', '"3.9"'))


@pytest.mark.parametrize("text", ["- a list", "a: [unclosed", ""])
def test_bad_yaml(text):
    with pytest.raises(ConfigError):
        parse_config(text)


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(tmp_path / "nope.yml")


def test_pytest_arguments():
    assert pytest_arguments("pytest -q -x") == ("-q", "-x")
    assert pytest_arguments("python -m pytest") == ()
    assert pytest_arguments("tox") is None
