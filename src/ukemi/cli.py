"""Command-line interface and composition root (spec 5.1, 12.2).

This is the only module that imports adapters: it reads the configuration, builds the
adapters and injects them into the use cases. Errors map to exit codes (spec 5.6).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import sys
import tempfile
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, ClassVar, Final, Literal

import typer
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ukemi import __version__, _logging
from ukemi.adapters.age_crypto import AgeCrypto
from ukemi.adapters.docker_sandbox import DockerSandbox
from ukemi.adapters.git_cli import GitCli
from ukemi.adapters.git_history import GitHistory
from ukemi.adapters.gitleaks import GitleaksScanner
from ukemi.adapters.host_tools import LocalHostTools
from ukemi.adapters.jsonl_store import JsonlStore
from ukemi.adapters.llm_anthropic import API_URL as ANTHROPIC_URL
from ukemi.adapters.llm_anthropic import AnthropicLlm
from ukemi.adapters.llm_openai_compatible import OpenAICompatibleLlm, OpenAICompatibleModels
from ukemi.adapters.llm_recorder import RecordingLlm
from ukemi.adapters.local_forge import LocalForge
from ukemi.adapters.local_sandbox import UnsafeLocalSandbox
from ukemi.adapters.pytest_runner import PytestEnvironmentFactory, PytestRunner
from ukemi.adapters.system_clock import SeededRandomSource, SystemClock
from ukemi.ai_catalog import catalog
from ukemi.application.ai import BudgetedLlm
from ukemi.application.ai_setup import choose_served_model
from ukemi.application.analyze import Analysis, AnalyzeRepository, AnalyzeRequest
from ukemi.application.context import BuildContextPack
from ukemi.application.drill import ParticipantClock, RunDrill, published_exercise
from ukemi.application.drill_answer import answer_name, exercise_name, read_answer
from ukemi.application.drill_messages import invitation, verdict
from ukemi.application.generate import ExerciseBundle, GenerateInjectedBug
from ukemi.application.generate_change import (
    ChangeRequestRun,
    GenerateChangeRequest,
    to_bundle,
)
from ukemi.application.init import detect, provider_value
from ukemi.application.init import render as render_config
from ukemi.application.judge import EvaluateSubmission
from ukemi.application.layout import detect_sources
from ukemi.application.local_cycle import (
    ExerciseGenerator,
    LocalCycleUseCases,
    RunLocalCycle,
    TryRequest,
)
from ukemi.application.publish import DRILL_SLOT_MINUTES, ExercisePage, PublishExercise
from ukemi.application.record import RecordResult
from ukemi.application.report import BuildReport, ReportRequest, ReportSettings, drill_attempts
from ukemi.application.report_page import render_page
from ukemi.application.report_view_overview import declaration_warnings, summary
from ukemi.application.run_report import RunReportBuilder
from ukemi.application.start import LOGIN, StartAttempt
from ukemi.application.validate import ValidateCandidate
from ukemi.config import CONFIG_FILE_NAME, UkemiConfig, load_config, parse_config
from ukemi.contracts.run_report import RunAi
from ukemi.domain.costs import Prices
from ukemi.domain.errors import (
    BudgetExceededError,
    ConfigError,
    GenerationFailedError,
    NotEligibleError,
    SecurityViolationError,
    UkemiError,
)
from ukemi.domain.models import Difficulty, ExerciseType, VerdictOutcome
from ukemi.domain.team import parse_team
from ukemi.ports.host import ToolStatus

if TYPE_CHECKING:
    from collections.abc import Iterator

    from ukemi.application.drill import Judgment, Timeline
    from ukemi.application.drill_answer import Answer
    from ukemi.application.local_cycle import TryResult
    from ukemi.contracts.exercise import ExerciseFile
    from ukemi.contracts.records import ResultRecord
    from ukemi.domain.measurement import Attempt
    from ukemi.ports.llm import Llm
    from ukemi.ports.sandbox import Sandbox

log = logging.getLogger("ukemi")

EXIT_OK: Final = 0
EXIT_NOTHING: Final = 1
EXIT_CONFIG: Final = 2
EXIT_SECURITY: Final = 3
EXIT_INTERNAL: Final = 70
_WEEK: Final = re.compile(r"^(\d{4})-W(\d{2})$")
_REFLOG_TIME: Final = re.compile(r"@\{([^}]+)\}")
DRILL_SECRETS: Final = "drill-secrets.json"
INBOX: Final = "inbox"  # where the organiser puts the answers participants send back
OUTBOX: Final = "send"  # one folder per participant: what to send them
# The layout of `ukemi drill new`: what to send, what came back, everything else hidden.
HIDDEN: Final = ".ukemi"
TO_SEND: Final = "send"
RECEIVED: Final = "received"
SELF_TEST_LOGIN: Final = "operator"
MAX_ANSWER_FILE_BYTES: Final = 16 * 1024 * 1024
_PROXY_VARIABLES: Final = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "PIP_INDEX_URL",
    "PIP_EXTRA_INDEX_URL",
)

app = typer.Typer(
    name="ukemi",
    help="Weekly drills on your own code base: generate, judge, map team mastery.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)


drill_app = typer.Typer(
    help="Drills on an exercise kept by `ukemi try --drill`: start, then judge, each participant.",
    no_args_is_help=True,
)
app.add_typer(drill_app, name="drill")


class _State:
    verbose = False
    json_output = False
    redaction: _logging.RedactionFilter | None = None
    # The AI client of each `ai` section, built at its first use in this process: its key has
    # left the environment then, so a second read would find none (`drill new` draws again).
    llms: ClassVar[dict[str, tuple[Llm, str]]] = {}


def _version(value: bool) -> None:  # noqa: FBT001 (Typer callback signature)
    if value:
        typer.echo(f"ukemi {__version__}")
        raise typer.Exit


@app.callback()
def main_options(
    *,
    verbose: Annotated[bool, typer.Option("--verbose", help="Debug logging.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
    version: Annotated[  # noqa: ARG001 (handled by the callback)
        bool,
        typer.Option("--version", callback=_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    """Global options."""
    _State.verbose = verbose
    _State.json_output = json_output
    _State.redaction = _logging.configure(verbose=verbose, ci=os.environ.get("CI") == "true")
    _State.llms = {}


# --------------------------------------------------------------------------- helpers


def _exit_code(error: UkemiError) -> int:
    if isinstance(error, SecurityViolationError):
        return EXIT_SECURITY
    if isinstance(error, ConfigError):
        return EXIT_CONFIG
    if isinstance(error, NotEligibleError | GenerationFailedError | BudgetExceededError):
        return EXIT_NOTHING
    return EXIT_INTERNAL


def _summary(text: str) -> None:
    """Explain the outcome in the GitHub Actions job summary when running there."""
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with Path(target).open("a", encoding="utf-8") as handle:
            handle.write(text.rstrip() + "\n")


@contextmanager
def _errors_to_exit_codes() -> Iterator[None]:
    try:
        yield
    except UkemiError as err:
        code = _exit_code(err)
        typer.echo(f"error: {err}", err=True)
        _summary(f"**Ukemi stopped:** {err}")
        raise typer.Exit(code) from err
    except (typer.Exit, typer.Abort):
        raise  # a deliberate exit code, not a bug
    except Exception as err:
        correlation = uuid.uuid4().hex[:12]
        log.exception("internal error (correlation id %s)", correlation)
        typer.echo(f"internal error, correlation id {correlation}: please report it", err=True)
        raise typer.Exit(EXIT_INTERNAL) from err


@contextmanager
def _work_root(keep: bool) -> Iterator[Path]:  # noqa: FBT001
    root = Path(tempfile.mkdtemp(prefix="ukemi-"))
    try:
        yield root
    finally:
        if keep:
            typer.echo(f"work directory kept: {root}", err=True)
        else:
            shutil.rmtree(root, ignore_errors=True)


def _config_for(repo: Path, config: Path | None) -> UkemiConfig:
    path = config or repo / CONFIG_FILE_NAME
    if not path.exists():
        raise ConfigError(f"no configuration: {path} does not exist (use --config)")
    return load_config(path)


def _week(value: str | None, now: datetime) -> tuple[int, int]:
    if value is None:
        year, week, _ = now.isocalendar()
        return year, week
    match = _WEEK.match(value)
    if not match:
        raise ConfigError(f"--week must look like 2026-W51, got {value!r}")
    return int(match.group(1)), int(match.group(2))


def _repository(repo: Path, explicit: str | None, vcs: GitCli) -> str:
    if explicit:
        return explicit
    from_env = os.environ.get("GITHUB_REPOSITORY")
    if from_env:
        return from_env
    return vcs.origin_slug(repo) or f"local/{repo.resolve().name}"


def sandbox_image(python: str) -> str:
    """Pinned sandbox image for a Python version, from the release's image table."""
    table = json.loads(resources.files("ukemi").joinpath("sandbox_images.json").read_text())
    image = table["images"].get(python)
    if image is None:
        raise ConfigError(f"no sandbox image for Python {python}")
    return str(image)


def _docker_sandbox(python: str, work_root: Path) -> DockerSandbox:
    build_env = {k: os.environ[k] for k in _PROXY_VARIABLES if os.environ.get(k)}
    ca = os.environ.get("UKEMI_SANDBOX_CA_BUNDLE")
    return DockerSandbox(
        sandbox_image(python),
        work_root,
        build_network=os.environ.get("UKEMI_SANDBOX_BUILD_NETWORK", "bridge"),
        build_env=build_env,
        ca_bundle=Path(ca) if ca else None,
    )


def _sandbox(python: str, work_root: Path, *, unsafe: bool) -> Sandbox:
    if not unsafe:
        return _docker_sandbox(python, work_root)
    typer.echo("WARNING: --unsafe runs generated and submitted code without isolation", err=True)
    factory, runner = PytestEnvironmentFactory(work_root), PytestRunner(work_root)
    return UnsafeLocalSandbox(python, factory, runner, work_root)


def _analyze_request(
    repo: Path,
    config: UkemiConfig,
    repository: str | None,
    week: str | None,
    run_index: int,
    vcs: GitCli,
    clock: SystemClock,
) -> AnalyzeRequest:
    year, iso_week = _week(week, clock.now())
    return AnalyzeRequest(
        repo=repo,
        config=config,
        repository=_repository(repo, repository, vcs),
        iso_year=year,
        iso_week=iso_week,
        run_index=run_index,
    )


# --------------------------------------------------------------------------- commands

RepoArg = Annotated[
    Path,
    typer.Argument(
        help="Product repository (a git working copy).",
        exists=True,
        file_okay=False,
        resolve_path=True,
    ),
]
ConfigOpt = Annotated[
    Path | None, typer.Option(help=f"Configuration file (default <repo>/{CONFIG_FILE_NAME}).")
]
RepositoryOpt = Annotated[str | None, typer.Option(help="owner/name used in the seed.")]
WeekOpt = Annotated[str | None, typer.Option(help="ISO week of the seed, e.g. 2026-W51.")]
RunIndexOpt = Annotated[int, typer.Option(min=0, help="Run index of the seed (manual reruns).")]
DifficultyOpt = Annotated[
    Difficulty | None, typer.Option(help="Keep only an exercise of this difficulty.")
]
KeepOpt = Annotated[bool, typer.Option("--keep-work", help="Keep the work directory.")]
UnsafeOpt = Annotated[
    bool, typer.Option("--unsafe", help="Run untrusted code WITHOUT a sandbox (tests only).")
]


@app.command()
def analyze(
    repo: RepoArg = Path(),
    config: ConfigOpt = None,
    out: Annotated[Path, typer.Option(help="Where to write analysis.json.")] = Path(
        "analysis.json"
    ),
    repository: RepositoryOpt = None,
    week: WeekOpt = None,
    run_index: RunIndexOpt = 0,
    keep_work: KeepOpt = False,
) -> None:
    """Profile the modules of a repository and draw the module of the week (spec 7.1)."""
    with _errors_to_exit_codes(), _work_root(keep_work) as work:
        loaded = _config_for(repo, config)
        vcs, clock = GitCli(), SystemClock()
        use_case = AnalyzeRepository(
            vcs,
            PytestEnvironmentFactory(work),
            PytestRunner(work),
            clock,
            SeededRandomSource(),
            work,
        )
        result = use_case.execute(
            _analyze_request(repo, loaded, repository, week, run_index, vcs, clock)
        )
        out.write_text(result.to_contract().to_json(), encoding="utf-8")
        chosen = result.chosen.path if result.chosen else "none (no eligible module)"
        eligible = sum(1 for p in result.profiles if p.eligible)
        typer.echo(f"{len(result.profiles)} modules, {eligible} eligible; drawn: {chosen}")
        typer.echo(f"wrote {out}")


TypeOpt = Annotated[
    ExerciseType,
    typer.Option("--type", help="injected_bug (no AI) or change_request (AI, needs a key)."),
]


def _api_key(variables: tuple[str, ...]) -> str:
    """The first key set among ``variables``; every one of them leaves the environment."""
    key = ""
    for name in variables:
        value = os.environ.pop(name, "")
        key = key or value
    if _State.redaction is not None and key:
        _State.redaction.add(key)
    return key


def _llm(config: UkemiConfig) -> tuple[Llm, str]:
    """The AI adapter of ``ai`` and the model it calls; the key is read once (Q-32).

    A self-hosted server is asked which models it serves, and how long a context, first.
    """
    ai = config.ai
    key = _api_key(ai.key_variables)
    if not key and ai.provider != "openai_compatible":  # a self-hosted server may need none
        variables = " or ".join(ai.key_variables)
        raise ConfigError(f"no API key for ai: {ai.provider}: set {variables}")
    prices, timeout_s = _prices(config), float(ai.timeout_seconds)
    base_url = str(ai.base_url) if ai.base_url is not None else None
    model = ai.model
    if ai.provider == "openai_compatible" and base_url is not None:
        directory = OpenAICompatibleModels(base_url=base_url, api_key=key, timeout_s=timeout_s)
        chosen = choose_served_model(model, directory)
        if not chosen.listed:
            typer.echo(f"warning: the server did not list its models; calling {model}", err=True)
        elif chosen.context_tokens is None:
            minimum = catalog().self_hosted.min_context_tokens
            typer.echo(
                f"warning: the server does not say the context window of {chosen.id}: make sure "
                f"it holds at least {minimum:,} tokens",
                err=True,
            )
        model = chosen.id
    if model is None:
        raise ConfigError("ai.model is not set")  # the configuration rules this out
    if ai.provider == "anthropic":
        root = (base_url or ANTHROPIC_URL).rstrip("/")
        llm: Llm = AnthropicLlm(
            api_key=key, model=model, prices=prices, timeout_s=timeout_s, base_url=root
        )
        return llm, model
    llm = OpenAICompatibleLlm(
        base_url=str(base_url),
        model=model,
        prices=prices,
        api_key=key,
        timeout_s=timeout_s,
        reasoning_effort=ai.reasoning_effort,
    )
    return llm, model


def _shared_llm(config: UkemiConfig) -> tuple[Llm, str]:
    """The AI client of ``config``, built once per process and reused by every draw."""
    section = config.ai.model_dump_json()
    if section not in _State.llms:
        _State.llms[section] = _llm(config)
    return _State.llms[section]


@app.command()
def init(
    repo: RepoArg = Path(),
    *,
    ai: Annotated[
        str | None,
        typer.Option(
            "--ai",
            help="The AI provider: openai, anthropic, or the URL of an OpenAI-compatible server "
            "(Ollama, vLLM, a gateway). Asked when not given; Ukemi never picks it.",
        ),
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Replace an existing file.")] = False,
) -> None:
    """Check Docker, gitleaks and Python, then write a first .ukemi.yml from the repository.

    One question only, the AI provider. Exits with 2 when a tool is not ready.
    """
    with _errors_to_exit_codes():
        target = repo / CONFIG_FILE_NAME
        if target.exists() and not force:
            raise ConfigError(f"{target} exists: ukemi init replaces it only with --force")
        statuses = LocalHostTools(os.environ.get("UKEMI_GITLEAKS", "gitleaks")).check()
        detected = detect(repo, f"{sys.version_info.major}.{sys.version_info.minor}")
        python = str(detected.python.value)
        image = sandbox_image(python).split("@")[0]
        statuses = (*statuses, ToolStatus("Python", ready=True, detail=f"{python}, image {image}"))
        for status in statuses:
            typer.echo(f"{'ready  ' if status.ready else 'MISSING'} {status.name}: {status.detail}")
        for label, found in (
            ("python", detected.python),
            ("sources", detected.sources),
            ("tests", detected.tests),
            ("install", detected.install),
        ):
            shown = found.value if isinstance(found.value, str) else ", ".join(found.value)
            typer.echo(f"{label}: {shown} ({found.source})")
        answer = (
            ai
            if ai is not None
            else typer.prompt(
                "AI provider: openai, anthropic, or the URL of an OpenAI-compatible server"
            )
        )
        provider = provider_value(answer)
        text = render_config(detected, provider, f"{SystemClock().now():%Y-%m-%d}")
        parse_config(text, str(target))  # never write a file that would not load
        target.write_text(text, encoding="utf-8")
        typer.echo(f"wrote {target}")
        if isinstance(provider, str):
            variable = catalog().providers[provider].key_variable
            typer.echo(f"the key is read from {variable}, or UKEMI_LLM_API_KEY")
        else:
            typer.echo("a server that needs a key reads it from UKEMI_LLM_API_KEY")
        if not all(status.ready for status in statuses):
            typer.echo("not ready yet: fix what is MISSING above before the first run", err=True)
            raise typer.Exit(EXIT_CONFIG)


@app.command(name="try")
def try_(
    repo: RepoArg = Path(),
    config: ConfigOpt = None,
    out: Annotated[Path, typer.Option(help="Output directory.")] = Path("ukemi-try"),
    submission: Annotated[
        Path | None, typer.Option(help="Unified diff to submit (default: the reference change).")
    ] = None,
    login: Annotated[
        str, typer.Option(help="Participant login in the local forge.")
    ] = SELF_TEST_LOGIN,
    repository: RepositoryOpt = None,
    week: WeekOpt = None,
    run_index: RunIndexOpt = 0,
    exercise_type: TypeOpt = ExerciseType.INJECTED_BUG,
    unsafe: UnsafeOpt = False,
    keep_work: KeepOpt = False,
    keep_ai_io: Annotated[
        bool,
        typer.Option(
            "--keep-ai-io",
            help="Write every AI prompt and answer to OUT/ai-io, to debug a rejected candidate.",
        ),
    ] = False,
    drill: Annotated[
        bool,
        typer.Option(
            "--drill",
            help=f"Keep the seal key in OUT/{DRILL_SECRETS} to judge participants later.",
        ),
    ] = False,
) -> None:
    """Run the whole cycle locally, without GitHub: generate, publish, start, submit, judge."""
    with _errors_to_exit_codes(), _work_root(keep_work) as work:
        run = _TryRun(
            repo=repo,
            config=config,
            out=out,
            login=login,
            repository=repository,
            week=week,
            run_index=run_index,
            exercise_type=exercise_type,
            unsafe=unsafe,
            keep_ai_io=keep_ai_io,
            drill=drill,
            submission=submission.read_text(encoding="utf-8") if submission else None,
        )
        result = _try(run, work)
        _print_try(result, out, out / "forge", drill=drill)
        if result.evaluation is None:
            raise typer.Exit(EXIT_NOTHING)


@dataclass(frozen=True, slots=True)
class _TryRun:
    """What one local cycle is run with, from ``try`` or ``drill new``."""

    repo: Path
    config: Path | None
    out: Path
    login: str
    repository: str | None
    week: str | None
    run_index: int
    exercise_type: ExerciseType
    unsafe: bool
    keep_ai_io: bool
    drill: bool
    submission: str | None = None
    page: ExercisePage | None = None
    difficulty: Difficulty | None = None


def _try(run: _TryRun, work: Path) -> TryResult:
    """Generate, publish and self-test one exercise in ``run.out``, emptied first."""
    if run.keep_ai_io:
        _check_keep_ai_io(run.exercise_type)
    loaded = _config_for(run.repo, run.config)
    if run.exercise_type not in loaded.exercises.types:
        raise ConfigError(f"--type {run.exercise_type} needs it in exercises.types")
    out = run.out
    out.mkdir(parents=True, exist_ok=True)
    forge_dir = out / "forge"
    shutil.rmtree(forge_dir, ignore_errors=True)
    (out / DRILL_SECRETS).unlink(missing_ok=True)  # it would name an exercise just removed
    vcs, clock, crypto = GitCli(), SystemClock(), AgeCrypto()
    scanner = GitleaksScanner(os.environ.get("UKEMI_GITLEAKS", "gitleaks"))
    factory, runner = PytestEnvironmentFactory(work), PytestRunner(work)
    sandbox = _sandbox(loaded.python, work, unsafe=run.unsafe)
    forge = LocalForge(forge_dir, clock, vcs)
    randomness = SeededRandomSource()
    validator = ValidateCandidate(sandbox, vcs, work)
    analyze = _analyze_request(
        run.repo, loaded, run.repository, run.week, run.run_index, vcs, clock
    )
    request = TryRequest(
        analyze=analyze,
        submission=run.submission,
        login=run.login,
        run_id=f"local-{clock.now():%Y%m%dT%H%M%SZ}",
    )
    year, iso_week = request.analyze.iso_year, request.analyze.iso_week
    generate: ExerciseGenerator
    if run.exercise_type is ExerciseType.CHANGE_REQUEST:
        ai_io = out / "ai-io" if run.keep_ai_io else None
        generate = _change_requests(
            loaded, scanner, validator, work, (year, iso_week), ai_io, run.difficulty
        )
    else:
        bugs = GenerateInjectedBug(runner, validator, randomness, work)

        def generate(analysis: Analysis, report: RunReportBuilder) -> ExerciseBundle:
            return bugs.execute(analysis, loaded, year, iso_week, report, secrets.token_hex(16))

    page = run.page or (ExercisePage.DRILL if run.drill else ExercisePage.GITHUB)
    use_cases = LocalCycleUseCases(
        analyze=AnalyzeRepository(vcs, factory, runner, clock, randomness, work),
        generate=generate,
        publish=PublishExercise(forge, crypto, clock, scanner, page),
        start=StartAttempt(forge),
        evaluate=EvaluateSubmission(forge, vcs, sandbox, crypto, clock, work),
        record=RecordResult(forge, JsonlStore(forge_dir / "results.jsonl")),
    )
    keys, salt = crypto.generate(), secrets.token_bytes(32)
    if _State.redaction is not None:
        _State.redaction.add(keys.secret)
        _State.redaction.add(salt.hex())
    result = RunLocalCycle(use_cases, forge, vcs, work).execute(request, keys, salt)
    _write_try_outputs(out, result)
    if run.drill and result.publication is not None:
        _save_drill_secrets(
            out,
            _DrillSecrets(
                exercise_id=result.publication.exercise.id,
                self_test_login=run.login,
                identity=keys.secret,
                salt=salt.hex(),
            ),
        )
    return result


def _change_requests(
    loaded: UkemiConfig,
    scanner: GitleaksScanner,
    validator: ValidateCandidate,
    work: Path,
    week: tuple[int, int],
    ai_io: Path | None,
    difficulty: Difficulty | None = None,
) -> ExerciseGenerator:
    """Generate change requests with the configured AI, recording the models that answered."""
    provider, model = _shared_llm(loaded)
    if ai_io is not None:
        provider = _recording(provider, ai_io)
    llm = BudgetedLlm(provider, loaded.ai.budget_eur, _prices(loaded), model)
    changes = GenerateChangeRequest(llm, BuildContextPack(scanner), validator, work)

    def generate(analysis: Analysis, report: RunReportBuilder) -> ExerciseBundle:
        run = ChangeRequestRun(
            analysis, loaded, *week, (), secrets.token_hex(16), difficulty=difficulty
        )
        try:
            return to_bundle(changes.execute(run, report), run, llm)
        finally:
            answered = tuple(sorted({call.model for call in llm.calls if call.ok}))
            ai = RunAi(
                provider=loaded.ai.provider,
                model=model,
                models_used=answered,
                catalog_version=catalog().version,
            )
            report.set_ai(ai)

    return generate


def _check_keep_ai_io(exercise_type: ExerciseType) -> None:
    """Refuse ``--keep-ai-io`` where it would put code and hidden tests in CI artifacts (Q-28)."""
    if os.environ.get("CI") == "true":
        raise ConfigError("--keep-ai-io is for a local run only and is refused when CI=true")
    if exercise_type is not ExerciseType.CHANGE_REQUEST:
        raise ConfigError("--keep-ai-io needs --type change_request: an injected bug calls no AI")


def _recording(provider: Llm, directory: Path) -> Llm:
    """Wrap ``provider`` so that its prompts and answers land in ``directory``, emptied first."""
    shutil.rmtree(directory, ignore_errors=True)
    typer.echo(
        f"WARNING: --keep-ai-io writes repository code and hidden tests to {directory}; "
        "do not commit or share it",
        err=True,
    )
    return RecordingLlm(provider, directory)


def _prices(config: UkemiConfig) -> Prices:
    return Prices(config.ai.price_eur_per_mtok.input, config.ai.price_eur_per_mtok.output)


def _write_try_outputs(out: Path, result: TryResult) -> None:
    (out / "run-report.json").write_text(result.report.to_json(), encoding="utf-8")
    if result.analysis is not None:
        (out / "analysis.json").write_text(result.analysis.to_contract().to_json(), "utf-8")
    if result.evaluation is not None:
        (out / "verdict.json").write_text(result.evaluation.record.to_json(), "utf-8")


def _print_try(result: TryResult, out: Path, forge_dir: Path, *, drill: bool) -> None:
    if _State.json_output:
        typer.echo(result.report.to_json())
        return
    if result.publication is None or result.evaluation is None:
        typer.echo(f"nothing published: {result.reason}")
        typer.echo(f"run report: {out / 'run-report.json'}")
        return
    exercise = result.publication.exercise
    record = result.evaluation.record
    typer.echo(f"exercise {exercise.id} ({exercise.type}, {exercise.difficulty}): {exercise.title}")
    typer.echo(f"module: {exercise.module}")
    typer.echo(
        f"verdict: {record.outcome}"
        f"{f' ({record.reason})' if record.reason else ''}, hidden tests "
        f"{record.hidden_passed}/{record.hidden_total}, regressions {record.regressions}"
    )
    if drill:
        typer.echo(f"drill kept: the seal key is in {out / DRILL_SECRETS}, keep it private")
        typer.echo(f"each participant starts with: ukemi drill start {out} --login <login>")
    else:
        typer.echo("to solve it yourself:")
        typer.echo(f"  git clone --branch {exercise.branch} {forge_dir / 'exercises.git'} solve")
        typer.echo("  # fix the bug, then: git -C solve diff > fix.patch")
        typer.echo(
            "  ukemi try <repo> --submission fix.patch   # same week and seed: same exercise"
        )
    typer.echo(f"outputs in {out}")


# --------------------------------------------------------------------------- drill


class _DrillSecrets(BaseModel):
    """What ``ukemi drill`` needs from the ``ukemi try --drill`` run that published the exercise.

    The identity opens the seal of the hidden tests and the salt keeps pseudonyms stable from
    one command to the next, so the file is owner-only and both values are redacted from logs.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    version: Literal[1] = 1
    exercise_id: str = Field(min_length=1)
    self_test_login: str = Field(min_length=1)
    identity: str = Field(min_length=1, repr=False)
    salt: str = Field(pattern=r"^[0-9a-f]{64}$", repr=False)


def _save_drill_secrets(out: Path, saved: _DrillSecrets) -> None:
    path = out / DRILL_SECRETS
    path.unlink(missing_ok=True)
    # Created owner-only in one step: a chmod after the write would leave a window.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(saved.model_dump_json(indent=2) + "\n")


def _drill_root(out: Path) -> Path:
    """Where a drill keeps its forge and seal key: ``.ukemi/`` since ``drill new``, or ``out``."""
    hidden = out / HIDDEN
    return hidden if (hidden / DRILL_SECRETS).exists() else out


def _load_drill_secrets(out: Path) -> _DrillSecrets:
    root = _drill_root(out)
    path = root / DRILL_SECRETS
    if not path.is_file() or not (root / "forge" / "forge.json").is_file():
        raise ConfigError(f"no drill in {out}: run `ukemi drill new` first")
    if path.stat().st_mode & 0o077:
        raise SecurityViolationError(f"{path} is readable by others: chmod 600 it")
    try:
        saved = _DrillSecrets.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as err:
        raise ConfigError(f"{path} is invalid: {err.error_count()} errors") from err
    if _State.redaction is not None:
        _State.redaction.add(saved.identity)
        _State.redaction.add(saved.salt)
    return saved


def _open_drill(out: Path, work: Path, *, unsafe: bool) -> tuple[RunDrill, _DrillSecrets]:
    saved = _load_drill_secrets(out)
    forge_dir = _drill_root(out) / "forge"
    vcs, clock = GitCli(), SystemClock()
    forge = LocalForge(forge_dir, clock, vcs)
    python = published_exercise(forge, vcs, saved.exercise_id).environment.python
    sandbox = _sandbox(python, work, unsafe=unsafe)
    store = JsonlStore(forge_dir / "results.jsonl")
    journal = JsonlStore(forge_dir / "drill.jsonl")
    evaluate = EvaluateSubmission(forge, vcs, sandbox, AgeCrypto(), clock, work)
    record = RecordResult(forge, store)
    drill = RunDrill(forge, vcs, StartAttempt(forge), evaluate, record, store, journal, clock, work)
    return drill, saved


def _participant(login: str, saved: _DrillSecrets) -> str:
    if not LOGIN.match(login):
        raise ConfigError(f"invalid login {login!r}: letters, digits and single hyphens")
    if login == saved.self_test_login:
        raise ConfigError(
            f"{login} is the login of the self-test of `ukemi try`: give the participant's own"
        )
    return login


DrillOutArg = Annotated[Path, typer.Argument(help="Output directory of `ukemi try --drill`.")]
LoginOpt = Annotated[str, typer.Option(help="Participant login (letters, digits, hyphens).")]


@drill_app.command(name="start")
def drill_start(
    out: DrillOutArg = Path("ukemi-try"),
    *,
    login: LoginOpt,
    bundle: Annotated[
        Path | None,
        typer.Option(
            dir_okay=False,
            help="For a participant on their own machine: write their branch to this .bundle, "
            "and next to it the instructions (.md) and the script that writes their answer.",
        ),
    ] = None,
) -> None:
    """Open the exercise for a participant: their answer branch, whose first commit is the start."""
    with _errors_to_exit_codes(), _work_root(keep=False) as work:
        drill, saved = _open_drill(out, work, unsafe=False)
        exercise = drill.exercise(saved.exercise_id)
        participant = _participant(login, saved)
        if bundle is not None:
            issued = drill.bundle(exercise.id, participant, bundle)
            typer.echo(f"{login} works from {issued.path}, on their own machine: {exercise.title}")
            sent = (issued.path.name, issued.instructions.name, issued.script.name)
            typer.echo(f"send them {', '.join(sent)}, nothing else")
            answer = answer_name(login)
            typer.echo(f"their slot starts when they clone it; they send back {answer}, then:")
            typer.echo(f"  ukemi drill submit {out} --answer {answer}")
            return
        started = drill.start(exercise.id, participant)
        opened = started.start.committed_at
        typer.echo(
            f"{login} {'opened' if started.created else 'had already opened'} {exercise.id} "
            f"at {_utc(opened)} UTC: {exercise.title}"
        )
        typer.echo(f"slot {DRILL_SLOT_MINUTES} min from the start, no AI assistant or completion")
        repository = (_drill_root(out) / "forge" / "exercises.git").resolve()
        typer.echo(f"  git clone --single-branch --branch {started.branch} {repository} solve")
        typer.echo("  # read solve/EXERCISE.md; when done, `git add` any new file, then:")
        typer.echo(f"  git -C solve diff origin/{started.branch} > fix.patch")
        typer.echo(f"  ukemi drill submit {out} --login {login} --patch fix.patch")


@drill_app.command(name="submit")
def drill_submit(
    out: DrillOutArg = Path("ukemi-try"),
    *,
    answer: Annotated[
        Path | None,
        typer.Option(
            exists=True,
            dir_okay=False,
            help="From a bundle: the <login>-answer.zip its script wrote, judged as it is.",
        ),
    ] = None,
    login: Annotated[str | None, typer.Option(help="Participant login, with --patch.")] = None,
    patch: Annotated[
        Path | None,
        typer.Option(exists=True, dir_okay=False, help="Unified diff against the exercise branch."),
    ] = None,
    opened_at: Annotated[
        str | None,
        typer.Option(
            help="From a bundle: when the participant cloned it, ISO 8601 with its zone, or "
            "the reflog line they sent."
        ),
    ] = None,
    submitted_at: Annotated[
        str | None,
        typer.Option(help="From a bundle: when the participant wrote the patch, ISO 8601."),
    ] = None,
    unsafe: UnsafeOpt = False,
    keep_work: KeepOpt = False,
) -> None:
    """Judge a participant's answer in the sandbox as their next attempt, and record the result.

    Either the answer file written by the bundle's script, or a login and a patch.
    """
    with _errors_to_exit_codes(), _work_root(keep_work) as work:
        if answer is not None and any(
            v is not None for v in (login, patch, opened_at, submitted_at)
        ):
            raise ConfigError("--answer holds the login, the patch and the times: give it alone")
        declared = _declared(opened_at, submitted_at)
        drill, saved = _open_drill(out, work, unsafe=unsafe)
        exercise = drill.exercise(saved.exercise_id)
        identity, salt = saved.identity, bytes.fromhex(saved.salt)
        if answer is not None:
            handed_in = _read_answer(answer)
            _participant(handed_in.login, saved)
            digest = hashlib.sha256(answer.read_bytes()).hexdigest()
            handed = drill.hand_in(exercise.id, handed_in, identity, salt, digest)
            typer.echo(verdict(handed, exercise.max_attempts))
            return
        if login is None or patch is None:
            raise ConfigError("give --answer, or --login with --patch")
        text = patch.read_text(encoding="utf-8")
        participant = _participant(login, saved)
        evaluation = drill.submit(exercise.id, participant, text, identity, salt, declared)
        _print_drill_verdict(evaluation.record, exercise.max_attempts)


def _read_answer(path: Path) -> Answer:
    if path.stat().st_size > MAX_ANSWER_FILE_BYTES:
        raise ConfigError(f"{path.name} is too large for an answer")
    return read_answer(path.read_bytes())


def _declared(opened_at: str | None, submitted_at: str | None) -> ParticipantClock | None:
    if opened_at is None and submitted_at is None:
        return None
    if opened_at is None or submitted_at is None:
        raise ConfigError("--opened-at and --submitted-at go together")
    return ParticipantClock(
        _moment(opened_at, "--opened-at"), _moment(submitted_at, "--submitted-at")
    )


def _moment(value: str, option: str) -> datetime:
    """An aware time, given alone or as the participant's reflog line ``HEAD@{<time>}: ...``."""
    found = _REFLOG_TIME.search(value)
    text = found.group(1) if found else value.strip()
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as err:
        raise ConfigError(f"{option} must be an ISO 8601 time, got {value!r}") from err
    if moment.tzinfo is None:
        raise ConfigError(f"{option} needs its time zone, for example {text}Z or {text}+01:00")
    return moment


@drill_app.command(name="new")
def drill_new(
    repo: RepoArg = Path(),
    *,
    participants: Annotated[
        str | None,
        typer.Option(
            "--for",
            help="Participants' logins, comma separated: one file to send each, made now. "
            "Leave it out to generate in advance, then `ukemi drill send` when sending.",
        ),
    ] = None,
    out: Annotated[
        Path,
        typer.Option(help=f"Drill directory: {TO_SEND}/ to send, {RECEIVED}/ for the answers."),
    ] = Path("ukemi-drill"),
    config: ConfigOpt = None,
    exercise_type: TypeOpt = ExerciseType.CHANGE_REQUEST,
    difficulty: DifficultyOpt = None,
    max_draws: Annotated[
        int,
        typer.Option(
            min=1, max=10, help="With --difficulty: generations to try at most, each in budget."
        ),
    ] = 3,
    repository: RepositoryOpt = None,
    week: WeekOpt = None,
    run_index: RunIndexOpt = 0,
    unsafe: UnsafeOpt = False,
    keep_work: KeepOpt = False,
) -> None:
    """Generate one exercise, check it against its own reference, and make each one's file.

    With --difficulty, only an exercise of that difficulty is kept: draws are made again, with
    the next run index, up to --max-draws, and the AI cost of all of them is shown.
    """
    with _errors_to_exit_codes(), _work_root(keep_work) as work:
        logins = _logins(participants) if participants is not None else ()
        if (out / HIDDEN / DRILL_SECRETS).exists() or (out / DRILL_SECRETS).exists():
            raise ConfigError(f"{out} already holds a drill, whose results would be lost: --out")
        if exercise_type is ExerciseType.INJECTED_BUG and difficulty not in {None, Difficulty.EASY}:
            raise ConfigError("an injected bug is a one-line fix, always easy: use change_request")
        hidden = out / HIDDEN
        draws = max_draws if difficulty is not None else 1
        spent = 0.0
        exercise = None
        for draw in range(draws):
            run = _TryRun(
                repo=repo,
                config=config,
                out=hidden,
                login=SELF_TEST_LOGIN,
                repository=repository,
                week=week,
                run_index=run_index + draw,
                exercise_type=exercise_type,
                unsafe=unsafe,
                keep_ai_io=False,
                drill=True,
                page=ExercisePage.PILOT,
                difficulty=difficulty,
            )
            result = _try(run, work)
            spent += result.report.total_cost_eur
            outcome, exercise = _draw_outcome(result, difficulty)
            if draws > 1 or exercise is None:
                cost = result.report.total_cost_eur
                typer.echo(f"draw {draw + 1} of {draws}: {outcome} (EUR {cost:.4f})")
            if exercise is not None:
                break
        if draws > 1:
            made = f"{draw + 1} draw" + ("s" if draw else "")
            typer.echo(f"AI cost of the {made}: EUR {spent:.4f}")
        if exercise is None:
            # A rejected exercise may have been published: `drill send` must not find it.
            (hidden / DRILL_SECRETS).unlink(missing_ok=True)
            typer.echo(f"no exercise kept: the run report is in {hidden / 'run-report.json'}")
            raise typer.Exit(EXIT_NOTHING)
        typer.echo(
            f"exercise {exercise.id} ({exercise.type}, {exercise.difficulty}): {exercise.title}"
        )
        (out / TO_SEND).mkdir(exist_ok=True)
        (out / RECEIVED).mkdir(exist_ok=True)
        if logins:
            _send(out, work, logins)
        else:
            typer.echo(
                f"generated in advance: when you send it, run ukemi drill send {out} --for L"
            )


def _draw_outcome(
    result: TryResult, difficulty: Difficulty | None
) -> tuple[str, ExerciseFile | None]:
    """What one draw of `drill new` gave, and its exercise when it can be sent."""
    if result.publication is None or result.evaluation is None:
        return f"nothing published, {result.reason}", None
    exercise, self_test = result.publication.exercise, result.evaluation.record
    if self_test.outcome is not VerdictOutcome.PASSED:
        return f"its reference change is {self_test.outcome}", None
    if difficulty is not None and exercise.difficulty is not difficulty:
        return f"{exercise.difficulty}, not {difficulty}", None
    return f"{exercise.difficulty} exercise {exercise.id}", exercise


@drill_app.command(name="send")
def drill_send(
    out: DrillOutArg = Path("ukemi-drill"),
    *,
    participants: Annotated[
        str, typer.Option("--for", help="Participants' logins, comma separated.")
    ],
    difficulty: DifficultyOpt = None,
    keep_work: KeepOpt = False,
) -> None:
    """Make the file to send each participant now: its time starts the 7 days of H3.

    With --difficulty, nothing is sent unless the drill's exercise has that difficulty.
    """
    with _errors_to_exit_codes(), _work_root(keep_work) as work:
        logins = _logins(participants)
        if difficulty is not None:
            drill, saved = _open_drill(out, work, unsafe=False)
            found = drill.exercise(saved.exercise_id).difficulty
            if found is not difficulty:
                raise ConfigError(
                    f"the exercise of {out} is {found}, not {difficulty}: generate another "
                    "with ukemi drill new --difficulty"
                )
        _send(out, work, logins)


def _send(out: Path, work: Path, logins: tuple[str, ...]) -> None:
    """Write ``send/exercise-<login>.sh`` for each login, with the message to send with it."""
    drill, saved = _open_drill(out, work, unsafe=False)
    folder = out / TO_SEND
    for login in logins:
        _participant(login, saved)
        if (folder / exercise_name(login)).exists():
            raise ConfigError(f"{folder / exercise_name(login)} exists: send that file")
    for login in logins:
        path = drill.exercise_script(saved.exercise_id, login, folder)
        typer.echo(f"\n──── to send to {login}, with {path} ────")
        typer.echo(invitation(login))
        typer.echo("────")
    typer.echo(
        f"\nsave each answer you receive in {out / RECEIVED} (any name), "
        f"then run: ukemi drill judge {out}"
    )


def _logins(text: str) -> tuple[str, ...]:
    """The participants of ``drill new``, checked before anything is generated."""
    logins = tuple(login.strip() for login in text.split(",") if login.strip())
    if not logins:
        raise ConfigError("--for names no participant")
    for login in logins:
        if not LOGIN.match(login):
            raise ConfigError(f"invalid login {login!r}: letters, digits and single hyphens")
        if login == SELF_TEST_LOGIN:
            raise ConfigError(f"{login} is the login of the self-test: give the participant's own")
    if len({login.lower() for login in logins}) != len(logins):
        raise ConfigError("--for names a participant twice")
    return logins


@drill_app.command(name="judge")
def drill_judge(
    out: DrillOutArg = Path("ukemi-drill"),
    *,
    unsafe: UnsafeOpt = False,
    keep_work: KeepOpt = False,
) -> None:
    """Judge every answer received and not judged yet, in the order they were handed in.

    The answers are in OUT/received (OUT/inbox for a drill made before `drill new` hid its
    files). For each one, a message to copy to the participant. An answer already judged is
    never judged again; one that is refused is said and left for next time. Exits with 2 when
    any was refused.
    """
    with _errors_to_exit_codes(), _work_root(keep_work) as work:
        drill, saved = _open_drill(out, work, unsafe=unsafe)
        exercise = drill.exercise(saved.exercise_id)
        inbox = out / (RECEIVED if _drill_root(out) != out else INBOX)
        files = sorted(inbox.glob("*.zip")) if inbox.is_dir() else []
        judged_before = drill.judged_answers(exercise.id)
        pending: dict[str, tuple[Path, Answer]] = {}
        before = refused = handled = 0
        for path in files:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest in judged_before or digest in pending:
                typer.echo(f"{path.name}: judged before")
                before += 1
                continue
            try:
                pending[digest] = (path, _read_answer(path))
                _participant(pending[digest][1].login, saved)
            except ConfigError as err:
                pending.pop(digest, None)
                typer.echo(f"{path.name}: refused, {err}")
                refused += 1
        order = sorted(pending.items(), key=lambda item: (item[1][1].submitted_at, item[1][0].name))
        identity, salt = saved.identity, bytes.fromhex(saved.salt)
        finished: list[str] = []
        for digest, (path, answer) in order:
            try:
                handed = drill.hand_in(exercise.id, answer, identity, salt, digest)
            except ConfigError as err:
                typer.echo(f"{path.name}: refused, {err}")
                refused += 1
                continue
            handled += 1
            typer.echo(f"\n──── to send to {answer.login} ({path.name}) ────")
            typer.echo(verdict(handed, exercise.max_attempts))
            typer.echo("────")
            if answer.last:
                finished.append(answer.login)
        if not files:
            typer.echo(f"no answer in {inbox} yet")
        else:
            typer.echo(f"\n{handled} handled now, {before} before, {refused} refused, in {inbox}")
        for login in finished:
            typer.echo(f"{login} has finished: send their second exercise (rule 2)")
        if refused:
            raise typer.Exit(EXIT_CONFIG)


@drill_app.command(name="status")
def drill_status(out: DrillOutArg = Path("ukemi-try")) -> None:
    """When each participant opened the exercise, and when each submission was judged."""
    with _errors_to_exit_codes(), _work_root(keep=False) as work:
        drill, saved = _open_drill(out, work, unsafe=False)
        exercise = drill.exercise(saved.exercise_id)
        timelines = drill.timelines(
            exercise.id, bytes.fromhex(saved.salt), exclude={saved.self_test_login}
        )
        if _State.json_output:
            typer.echo(json.dumps([_timeline_json(t) for t in timelines], indent=2))
            return
        typer.echo(f"exercise {exercise.id}: {exercise.title}")
        typer.echo(f"slot: {DRILL_SLOT_MINUTES} min from each opening; times in UTC")
        if not timelines:
            typer.echo("nobody has started yet")
        for timeline in timelines:
            if timeline.remote:
                typer.echo(
                    f"{timeline.login}: bundle made {_utc(timeline.opened_at)}, works on their own "
                    "machine: the exercise time is the one they declared, not Ukemi's"
                )
            else:
                typer.echo(f"{timeline.login}: opened {_utc(timeline.opened_at)}")
            if not timeline.judgments:
                typer.echo("  no submission yet")
            for judgment in timeline.judgments:
                typer.echo(f"  {_judgment_line(judgment)}")
            typer.echo(f"  {_survey_line(timeline)}")


def _survey_line(timeline: Timeline) -> str:
    """Whether the exercise is finished, and what the survey means for H2 (rules 4 and 5)."""
    survey = timeline.survey
    passed = any(j.record.outcome is VerdictOutcome.PASSED for j in timeline.judgments)
    if survey is None:
        excluded = ": its pass is excluded from H2 (rule 5)" if passed else ""
        return f"survey not back, not finished{excluded}"
    how = "gave up" if timeline.abandoned else "finished"
    line = (
        f"survey back, {how}: {survey.minutes} min felt, clarity {survey.clarity}/5, "
        f"another one: {'yes' if survey.again else 'no'}, "
        f"assistant: {'yes' if survey.assistant else 'no'}"
    )
    if survey.assistant:
        line += " (excluded from H2)"
    return line + (f', "{survey.comment}"' if survey.comment else "")


def _judgment_line(judgment: Judgment) -> str:
    record = judgment.record
    verdict = (
        f"{record.outcome}{f' ({record.reason})' if record.reason else ''}, hidden tests "
        f"{record.hidden_passed}/{record.hidden_total}"
    )
    head = f"attempt {record.attempt}: judged {_utc(record.judged_at)}"
    spent = judgment.exercise_time
    if spent is None:
        return f"{head}, no time declared: {verdict}"
    minutes, seconds = divmod(int(spent.total_seconds()), 60)
    took = f"{minutes} min {seconds:02d} s{'' if judgment.within_slot else ' (after the slot)'}"
    if judgment.declared is None:
        return f"{head}, {took} after opening: {verdict}"
    declared = judgment.declared
    return (
        f"{head}; declared opened {_utc(declared.opened_at)}, submitted "
        f"{_utc(declared.submitted_at)}, {took}: {verdict}"
    )


def _utc(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%Y-%m-%d %H:%M:%S}"


def _iso(moment: datetime | None) -> str | None:
    return None if moment is None else moment.astimezone(UTC).isoformat()


def _judgment_json(judgment: Judgment) -> dict[str, object]:
    declared, spent = judgment.declared, judgment.exercise_time
    return {
        "attempt": judgment.record.attempt,
        "judged_at": judgment.record.judged_at.astimezone(UTC).isoformat(),
        "seconds_since_start": int(judgment.elapsed.total_seconds()),
        "declared_opened_at": _iso(declared.opened_at if declared else None),
        "declared_submitted_at": _iso(declared.submitted_at if declared else None),
        "exercise_seconds": None if spent is None else int(spent.total_seconds()),
        "within_slot": judgment.within_slot,
        "outcome": str(judgment.record.outcome),
        "reason": None if judgment.record.reason is None else str(judgment.record.reason),
        "hidden_passed": judgment.record.hidden_passed,
        "hidden_total": judgment.record.hidden_total,
        "regressions": judgment.record.regressions,
    }


def _timeline_json(timeline: Timeline) -> dict[str, object]:
    return {
        "login": timeline.login,
        "remote": timeline.remote,
        "started_at": timeline.opened_at.astimezone(UTC).isoformat(),
        "judgments": [_judgment_json(judgment) for judgment in timeline.judgments],
    }


def _print_drill_verdict(record: ResultRecord, max_attempts: int) -> None:
    if _State.json_output:
        typer.echo(record.to_json())
        return
    typer.echo(
        f"attempt {record.attempt} of {max_attempts}, {record.duration_min} min after the start: "
        f"{record.outcome}{f' ({record.reason})' if record.reason else ''}, hidden tests "
        f"{record.hidden_passed}/{record.hidden_total}, regressions {record.regressions}"
    )


@app.command()
def report(
    repo: RepoArg = Path(),
    *,
    out: Annotated[Path, typer.Option(help="The HTML file to write.")] = Path("report.html"),
    drills: Annotated[
        list[Path] | None,
        typer.Option(help="A drill directory made by `ukemi drill new`; repeat for several."),
    ] = None,
    team: Annotated[
        Path | None,
        typer.Option(
            help="The team: one person per line, the e-mails and names they commit under."
        ),
    ] = None,
    config: ConfigOpt = None,
) -> None:
    """Write one HTML page: which modules the current team still knows (knowledge-model.md).

    Estimated from git history, measured by drills when given; the page shows counts only.
    """
    with _errors_to_exit_codes(), _work_root(keep=False) as work:
        root = repo.resolve()
        members = parse_team(team.read_text(encoding="utf-8")) if team is not None else None
        attempts = tuple(a for directory in drills or () for a in _drill_attempts(directory, work))
        settings, taken = _report_settings(root, config)
        if taken is not None:
            typer.echo(taken)
        request = ReportRequest(root, root.name, settings, members, attempts, SystemClock().now())
        built = BuildReport(GitHistory()).execute(request)
        out.write_text(render_page(built, __version__), encoding="utf-8")
        layer = built.layer
        typer.echo(f"wrote {out}: {summary(layer)}" if layer else f"wrote {out}")
        for warning in declaration_warnings(layer) if layer else ():
            typer.echo(warning)
        if built.unknown_co_authors:
            # Named here for the person who runs the command, never on the page.
            typer.echo(
                "Co-authored-by trailers that name no known agent; their commits count as "
                "their authors' own (add an agent to known_agents in .ukemi.yml):"
            )
            for value in built.unknown_co_authors:
                typer.echo(f"  {value}")


def _report_settings(repo: Path, config: Path | None) -> tuple[ReportSettings, str | None]:
    """The configuration's settings; without one, the layout `ukemi init` would find.

    The second value says, for a repository without configuration, which sources were taken.
    """
    if config is not None or (repo / CONFIG_FILE_NAME).exists():
        return ReportSettings.from_config(_config_for(repo, config)), None
    try:
        found = detect_sources(repo)
    except ConfigError:
        return ReportSettings(), f"sources: . (no layout found, no {CONFIG_FILE_NAME})"
    sources = (found.value,) if isinstance(found.value, str) else found.value
    line = f"sources: {', '.join(sources)} ({found.source}, no {CONFIG_FILE_NAME})"
    return ReportSettings(sources=sources), line


def _drill_attempts(directory: Path, work: Path) -> tuple[Attempt, ...]:
    """The attempts one drill directory contributes to the measurement."""
    drill, saved = _open_drill(directory, work, unsafe=False)
    exercise = drill.exercise(saved.exercise_id)
    timelines = drill.timelines(
        exercise.id, bytes.fromhex(saved.salt), exclude={saved.self_test_login}
    )
    return drill_attempts(exercise, timelines)


def main() -> None:
    """Entry point of the ``ukemi`` command."""
    app()
