"""Schema and loading of ``.ukemi.yml`` (spec 6.4).

The file is parsed with ``yaml.safe_load`` into a pydantic model that rejects unknown keys,
normalizes paths and validates every glob.
"""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Annotated, Final, Literal, Self

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    ValidationError,
    model_validator,
)

from ukemi.domain.errors import ConfigError
from ukemi.domain.models import ExerciseType
from ukemi.domain.paths import UnsafePathError, normalize_relative, validate_glob

SUPPORTED_PYTHON = ("3.10", "3.11", "3.12", "3.13")
CONFIG_FILE_NAME = ".ukemi.yml"
MAX_CONFIG_BYTES = 64 * 1024


def _relative_path(value: str) -> str:
    if value in {".", "./"}:
        return "."
    try:
        return normalize_relative(value.rstrip("/"))
    except UnsafePathError as err:
        raise ValueError(str(err)) from err


def _glob(value: str) -> str:
    return validate_glob(value)


def _command(value: str) -> str:
    try:
        argv = shlex.split(value)
    except ValueError as err:
        raise ValueError(f"cannot parse command {value!r}: {err}") from err
    if not argv:
        raise ValueError("empty command")
    return value


def pytest_arguments(command: str) -> tuple[str, ...] | None:
    """Return the arguments after ``pytest`` / ``python -m pytest``, or None if neither."""
    argv = shlex.split(command)
    if argv[:1] == ["pytest"]:
        return tuple(argv[1:])
    if argv[:3] == ["python", "-m", "pytest"]:
        return tuple(argv[3:])
    return None


RelativePathStr = Annotated[str, AfterValidator(_relative_path)]
GlobStr = Annotated[str, AfterValidator(_glob)]
CommandStr = Annotated[str, AfterValidator(_command)]


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TestsConfig(_Section):
    """How the product's suite runs."""

    __test__ = False  # not a pytest test class, despite the name

    command: CommandStr = "pytest -q"
    paths: tuple[RelativePathStr, ...] = ("tests",)
    timeout_minutes: int = Field(default=10, ge=1, le=60)

    @model_validator(mode="after")
    def _pytest_only(self) -> Self:
        if pytest_arguments(self.command) is None:
            raise ValueError("tests.command must start with 'pytest' or 'python -m pytest'")
        return self


class ExercisesConfig(_Section):
    """Cadence and rules of exercises."""

    types: tuple[ExerciseType, ...] = (ExerciseType.CHANGE_REQUEST,)
    target_minutes: int = Field(default=30, ge=5, le=240)
    max_attempts: int = Field(default=2, ge=1, le=10)
    open_days: int = Field(default=7, ge=1, le=30)
    module_cooldown_weeks: int = Field(default=4, ge=0, le=52)


class SealConfig(_Section):
    """The age recipient hidden tests are sealed for."""

    public_key: Annotated[str, StringConstraints(pattern=r"^age1[02-9ac-hj-np-z]{58}$")]


class GenerationConfig(_Section):
    """Candidate loop."""

    max_candidates: int = Field(default=5, ge=1, le=20)


class Prices(_Section):
    """Prices used for cost accounting, in EUR per million tokens."""

    input: float = Field(ge=0)
    output: float = Field(ge=0)


# Output tokens OpenAI advises reserving for reasoning and answer together (Q-31).
REASONING_OUTPUT_FLOOR: Final = 25_000


class AiConfig(_Section):
    """The AI provider the client approved."""

    provider: Literal["anthropic", "openai_compatible"]
    model: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    base_url: HttpUrl | None = None
    budget_eur: float = Field(default=1.0, gt=0, le=100)
    price_eur_per_mtok: Prices
    # Spec 9.2 fixes 120 seconds per call; a self-hosted model on modest hardware needs more to
    # write a long answer (Q-25).
    timeout_seconds: int = Field(default=120, ge=10, le=1800)
    # A thinking model spends its output tokens on reasoning before it answers, and long answers
    # get cut; "none" turns the reasoning off on Ollama (Q-26). Sent only when set.
    reasoning_effort: Literal["none", "minimal", "low", "medium", "high"] | None = None
    # A reasoning model counts its reasoning against the same output limit as its answer, so
    # the 4,000 tokens of P4 to P6 cut it off (Q-31). Null: 25,000 when reasoning_effort asks
    # for reasoning, as OpenAI advises, and the ceilings of spec 9.3 otherwise.
    min_output_tokens: int | None = Field(default=None, ge=1_000, le=128_000)

    @property
    def output_floor(self) -> int:
        """The least output ceiling of any prompt; 0 keeps the ceilings of spec 9.3."""
        if self.min_output_tokens is not None:
            return self.min_output_tokens
        if self.reasoning_effort not in {None, "none"}:
            return REASONING_OUTPUT_FLOOR
        return 0

    @model_validator(mode="after")
    def _provider_specific_keys(self) -> Self:
        if self.provider == "openai_compatible" and self.base_url is None:
            raise ValueError("ai.base_url is required when ai.provider is openai_compatible")
        if self.provider != "openai_compatible" and self.reasoning_effort is not None:
            raise ValueError(
                "ai.reasoning_effort applies only when ai.provider is openai_compatible"
            )
        return self


class PrivacyConfig(_Section):
    """k-anonymity of the mastery map."""

    min_group_size: int = Field(default=3, ge=3, le=50)


class UkemiConfig(_Section):
    """Root of ``.ukemi.yml``."""

    version: Literal[1]
    language: Literal["python"] = "python"
    python: Literal["3.10", "3.11", "3.12", "3.13"]
    install: CommandStr
    sources: tuple[RelativePathStr, ...] = Field(min_length=1)
    tests: TestsConfig = Field(default_factory=TestsConfig)
    critical_paths: tuple[GlobStr, ...] = ()
    exclude: tuple[GlobStr, ...] = ()
    exercises: ExercisesConfig = Field(default_factory=ExercisesConfig)
    exercise_repository: Annotated[
        str, StringConstraints(pattern=r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")
    ]
    seal: SealConfig
    generation: GenerationConfig = Field(default_factory=GenerationConfig)
    ai: AiConfig
    known_agents: tuple[Annotated[str, StringConstraints(min_length=2)], ...] = (
        "Claude",
        "Copilot",
        "Cursor",
        "Codex",
        "Devin",
    )
    privacy: PrivacyConfig = Field(default_factory=PrivacyConfig)

    @property
    def install_argv(self) -> tuple[str, ...]:
        """The install command as an argument list (no shell is ever involved)."""
        return tuple(shlex.split(self.install))

    @property
    def pytest_args(self) -> tuple[str, ...]:
        """Arguments of ``tests.command`` after ``pytest`` (or ``python -m pytest``)."""
        arguments = pytest_arguments(self.tests.command)
        return arguments if arguments is not None else ()


def parse_config(text: str, origin: str = CONFIG_FILE_NAME) -> UkemiConfig:
    """Parse the YAML text of a configuration file.

    Raises:
        ConfigError: The YAML is invalid, or the content breaks the schema; the message lists
            every problem with its key.
    """
    if len(text.encode()) > MAX_CONFIG_BYTES:
        raise ConfigError(f"{origin}: larger than {MAX_CONFIG_BYTES} bytes")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as err:
        raise ConfigError(f"{origin}: invalid YAML: {err}") from err
    if not isinstance(data, dict):
        raise ConfigError(f"{origin}: expected a mapping at the top level")
    try:
        return UkemiConfig.model_validate(data)
    except ValidationError as err:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in error['loc']) or '<root>'}: {error['msg']}"
            for error in err.errors(include_url=False)
        )
        raise ConfigError(f"{origin}: {problems}") from err


def load_config(path: Path) -> UkemiConfig:
    """Read and parse a configuration file.

    Raises:
        ConfigError: The file is missing, unreadable or invalid.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as err:
        raise ConfigError(f"cannot read {path}: {err.strerror}") from err
    return parse_config(text, str(path))
