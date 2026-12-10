"""Command-line interface and composition root (spec 5.1, 12.2).

This is the only module that imports adapters: it reads the configuration, builds the
adapters and injects them into the use cases. Errors map to exit codes (spec 5.6).
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Final, Literal

import typer
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ukemi import __version__, _logging
from ukemi.adapters.age_crypto import AgeCrypto
from ukemi.adapters.docker_sandbox import DockerSandbox
from ukemi.adapters.git_cli import GitCli
from ukemi.adapters.gitleaks import GitleaksScanner
from ukemi.adapters.jsonl_store import JsonlStore
from ukemi.adapters.llm_anthropic import AnthropicLlm
from ukemi.adapters.llm_openai_compatible import OpenAICompatibleLlm
from ukemi.adapters.llm_recorder import RecordingLlm
from ukemi.adapters.local_forge import LocalForge
from ukemi.adapters.local_sandbox import UnsafeLocalSandbox
from ukemi.adapters.pytest_runner import PytestEnvironmentFactory, PytestRunner
from ukemi.adapters.system_clock import SeededRandomSource, SystemClock
from ukemi.application.ai import BudgetedLlm
from ukemi.application.analyze import Analysis, AnalyzeRepository, AnalyzeRequest
from ukemi.application.context import BuildContextPack
from ukemi.application.drill import ParticipantClock, RunDrill, published_exercise
from ukemi.application.drill_answer import answer_name, read_answer
from ukemi.application.generate import ExerciseBundle, GenerateInjectedBug
from ukemi.application.generate_change import (
    ChangeRequestRun,
    GenerateChangeRequest,
    to_bundle,
)
from ukemi.application.judge import EvaluateSubmission
from ukemi.application.local_cycle import (
    ExerciseGenerator,
    LocalCycleUseCases,
    RunLocalCycle,
    TryRequest,
)
from ukemi.application.publish import DRILL_SLOT_MINUTES, ExercisePage, PublishExercise
from ukemi.application.record import RecordResult
from ukemi.application.run_report import RunReportBuilder
from ukemi.application.start import LOGIN, StartAttempt
from ukemi.application.validate import ValidateCandidate
from ukemi.config import CONFIG_FILE_NAME, UkemiConfig, load_config
from ukemi.domain.costs import Prices
from ukemi.domain.errors import (
    BudgetExceededError,
    ConfigError,
    GenerationFailedError,
    NotEligibleError,
    SecurityViolationError,
    UkemiError,
)
from ukemi.domain.models import ExerciseType

if TYPE_CHECKING:
    from collections.abc import Iterator

    from ukemi.application.drill import Judgment, Timeline
    from ukemi.application.drill_answer import Answer
    from ukemi.application.local_cycle import TryResult
    from ukemi.contracts.records import ResultRecord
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


def _llm(config: UkemiConfig) -> Llm:
    """The AI adapter of ``ai.provider``; the key is read once and removed from the environment."""
    key = os.environ.pop("UKEMI_LLM_API_KEY", "")
    if _State.redaction is not None and key:
        _State.redaction.add(key)
    prices = _prices(config)
    timeout_s = float(config.ai.timeout_seconds)
    if config.ai.provider == "anthropic":
        return AnthropicLlm(api_key=key, model=config.ai.model, prices=prices, timeout_s=timeout_s)
    return OpenAICompatibleLlm(
        base_url=str(config.ai.base_url),
        model=config.ai.model,
        prices=prices,
        api_key=key,
        timeout_s=timeout_s,
        reasoning_effort=config.ai.reasoning_effort,
    )


@app.command(name="try")
def try_(
    repo: RepoArg = Path(),
    config: ConfigOpt = None,
    out: Annotated[Path, typer.Option(help="Output directory.")] = Path("ukemi-try"),
    submission: Annotated[
        Path | None, typer.Option(help="Unified diff to submit (default: the reference change).")
    ] = None,
    login: Annotated[str, typer.Option(help="Participant login in the local forge.")] = "operator",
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
        if keep_ai_io:
            _check_keep_ai_io(exercise_type)
        loaded = _config_for(repo, config)
        if exercise_type not in loaded.exercises.types:
            raise ConfigError(f"ukemi try --type {exercise_type} needs it in exercises.types")
        patch = submission.read_text(encoding="utf-8") if submission else None
        out.mkdir(parents=True, exist_ok=True)
        forge_dir = out / "forge"
        shutil.rmtree(forge_dir, ignore_errors=True)
        (out / DRILL_SECRETS).unlink(missing_ok=True)  # it would name an exercise just removed
        vcs, clock, crypto = GitCli(), SystemClock(), AgeCrypto()
        scanner = GitleaksScanner(os.environ.get("UKEMI_GITLEAKS", "gitleaks"))
        factory, runner = PytestEnvironmentFactory(work), PytestRunner(work)
        sandbox = _sandbox(loaded.python, work, unsafe=unsafe)
        forge = LocalForge(forge_dir, clock, vcs)
        randomness = SeededRandomSource()
        validator = ValidateCandidate(sandbox, vcs, work)
        request = TryRequest(
            analyze=_analyze_request(repo, loaded, repository, week, run_index, vcs, clock),
            submission=patch,
            login=login,
            run_id=f"local-{clock.now():%Y%m%dT%H%M%SZ}",
        )
        year, iso_week = request.analyze.iso_year, request.analyze.iso_week
        generate: ExerciseGenerator
        if exercise_type is ExerciseType.CHANGE_REQUEST:
            provider = _llm(loaded)
            if keep_ai_io:
                provider = _recording(provider, out / "ai-io")
            llm = BudgetedLlm(provider, loaded.ai.budget_eur, _prices(loaded), loaded.ai.model)
            changes = GenerateChangeRequest(llm, BuildContextPack(scanner), validator, work)

            def generate(analysis: Analysis, report: RunReportBuilder) -> ExerciseBundle:
                run = ChangeRequestRun(analysis, loaded, year, iso_week, (), secrets.token_hex(16))
                return to_bundle(changes.execute(run, report), run, llm)

        else:
            bugs = GenerateInjectedBug(runner, validator, randomness, work)

            def generate(analysis: Analysis, report: RunReportBuilder) -> ExerciseBundle:
                return bugs.execute(analysis, loaded, year, iso_week, report)

        use_cases = LocalCycleUseCases(
            analyze=AnalyzeRepository(vcs, factory, runner, clock, randomness, work),
            generate=generate,
            publish=PublishExercise(
                forge, crypto, clock, scanner, ExercisePage.DRILL if drill else ExercisePage.GITHUB
            ),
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
        if drill and result.publication is not None:
            _save_drill_secrets(
                out,
                _DrillSecrets(
                    exercise_id=result.publication.exercise.id,
                    self_test_login=login,
                    identity=keys.secret,
                    salt=salt.hex(),
                ),
            )
        _print_try(result, out, forge_dir, drill=drill)
        if result.evaluation is None:
            raise typer.Exit(EXIT_NOTHING)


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


def _load_drill_secrets(out: Path) -> _DrillSecrets:
    path = out / DRILL_SECRETS
    if not path.is_file() or not (out / "forge" / "forge.json").is_file():
        raise ConfigError(f"no drill in {out}: run `ukemi try --drill --out {out}` first")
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
    forge_dir = out / "forge"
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
        repository = (out / "forge" / "exercises.git").resolve()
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
            help="From a bundle: the <login>-reponse.zip its script wrote, judged as it is.",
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
            evaluation = drill.submit_answer(exercise.id, handed_in, identity, salt)
        elif login is not None and patch is not None:
            text = patch.read_text(encoding="utf-8")
            participant = _participant(login, saved)
            evaluation = drill.submit(exercise.id, participant, text, identity, salt, declared)
        else:
            raise ConfigError("give --answer, or --login with --patch")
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


def main() -> None:
    """Entry point of the ``ukemi`` command."""
    app()
