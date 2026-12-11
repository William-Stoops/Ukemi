"""``ukemi report``: what the page shows, assembled from git and drills (knowledge-model.md).

The model is pure (``domain.knowledge``, ``measurement``, ``priority``); this use case reads the
repository through the ``History`` port, picks the modules, and runs the model today and on the
same day of each of the eleven months before, for the curve of well-known code.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING, Final

from ukemi.application.analyze import fan_in_by_path, import_graph, import_roots
from ukemi.application.report_areas import AreaLayer, LayerInputs, build_area_layer
from ukemi.config import UkemiConfig
from ukemi.domain.areas import DeclaredArea
from ukemi.domain.authorship import unknown_co_authors
from ukemi.domain.knowledge import (
    ModelParams,
    churn,
    estimate,
    module_histories,
    person_key,
    recent_people,
)
from ukemi.domain.measurement import Attempt, Measurement, measure
from ukemi.domain.models import ExerciseType, VerdictOutcome
from ukemi.domain.paths import is_within, matches_any
from ukemi.domain.priority import (
    Assessment,
    Source,
    assess,
    look_first,
    monthly_samples,
    well_known_share,
)
from ukemi.domain.profiling import candidate_modules, count_code_lines

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
    from datetime import datetime
    from pathlib import Path

    from ukemi.application.drill import Timeline
    from ukemi.contracts.exercise import ExerciseFile
    from ukemi.domain.authorship import AuthoredCommit
    from ukemi.domain.knowledge import ModuleHistory
    from ukemi.domain.priority import Assessment
    from ukemi.domain.team import Member
    from ukemi.ports.history import History

_PYTHON: Final = ".py"
_PYPROJECT: Final = "pyproject.toml"
_MINUTE: Final = timedelta(minutes=1)
_DEFAULT_AGENTS: Final[tuple[str, ...]] = UkemiConfig.model_fields["known_agents"].default


@dataclass(frozen=True, slots=True)
class ReportSettings:
    """What ``.ukemi.yml`` says about modules; defaults for a repository without one (1)."""

    sources: tuple[str, ...] = (".",)
    test_paths: tuple[str, ...] = ("tests", "test")
    exclude: tuple[str, ...] = (
        "setup.py",
        *(f"{folder}/**" for folder in ("doc", "docs", "examples", "misc", "scripts", "tools")),
        *(f"{folder}/**" for folder in ("bench", "benchmarks")),
    )
    critical_paths: tuple[str, ...] = ()
    not_critical: tuple[str, ...] = ()
    areas: tuple[DeclaredArea, ...] = ()
    known_agents: tuple[str, ...] = _DEFAULT_AGENTS
    min_group: int = 3

    @classmethod
    def from_config(cls, config: UkemiConfig) -> ReportSettings:
        """The settings of a configured repository."""
        return cls(
            sources=config.sources,
            test_paths=config.tests.paths,
            exclude=config.exclude,
            critical_paths=config.critical_paths,
            not_critical=config.not_critical,
            areas=tuple(DeclaredArea(area.name, area.paths) for area in config.areas),
            known_agents=config.known_agents,
            min_group=config.privacy.min_group_size,
        )


@dataclass(frozen=True, slots=True)
class ReportRequest:
    """One report: the repository, its settings, the team and the drills' attempts."""

    repo: Path
    name: str
    settings: ReportSettings
    members: tuple[Member, ...] | None
    attempts: tuple[Attempt, ...]
    now: datetime


@dataclass(frozen=True, slots=True)
class Report:
    """Everything the page shows, which is counts only.

    ``unknown_co_authors`` is the one exception: the command prints those trailers for the
    person who runs it, and the page shows only how many there are.
    """

    name: str
    now: datetime
    assessments: tuple[Assessment, ...]
    look_first: tuple[Assessment, ...]
    share: float
    months: tuple[tuple[datetime, float | None], ...]  # None before the first commit
    team_size: int
    team_from_file: bool
    drilled_modules: int
    measured_modules: int
    unknown_co_authors: tuple[str, ...] = ()
    layer: AreaLayer | None = None


@dataclass(frozen=True, slots=True)
class _Team:
    people: frozenset[str]
    person: Callable[[str, str], str]


class BuildReport:
    """Run the knowledge model on a repository, today and month by month."""

    def __init__(self, history: History, params: ModelParams | None = None) -> None:
        """Inject the history port and the model's parameters."""
        self._history = history
        self._params = params or ModelParams()

    def execute(self, request: ReportRequest) -> Report:
        """Assess every module today, and the share of well-known code over twelve months."""
        params = replace(self._params, min_group=request.settings.min_group)
        commits = self._history.commits(request.repo)
        team = self._team(request, commits, params)
        sources = self._modules(request.repo, "HEAD", request.settings)
        today, histories, graph = self._today(request, commits, team, sources, params)
        months = [
            (when, self._share_at(request, commits, team, when, params))
            for when in monthly_samples(request.now)[:-1]
        ]
        months.append((request.now, well_known_share(today)))
        return Report(
            name=request.name,
            now=request.now,
            assessments=today,
            look_first=look_first(today),
            share=well_known_share(today),
            months=tuple(months),
            team_size=len(team.people),
            team_from_file=request.members is not None,
            drilled_modules=sum(1 for a in today if a.measurement is not None),
            measured_modules=sum(1 for a in today if a.source is Source.MEASURED),
            unknown_co_authors=unknown_co_authors(commits, request.settings.known_agents),
            layer=self._layer(request, commits, team, sources, (today, histories, graph), params),
        )

    def _today(
        self,
        request: ReportRequest,
        commits: Sequence[AuthoredCommit],
        team: _Team,
        sources: Mapping[str, str],
        params: ModelParams,
    ) -> tuple[tuple[Assessment, ...], dict[str, ModuleHistory], dict[str, frozenset[str]]]:
        """Today's assessments, with the histories and the import graph they come from."""
        settings = request.settings
        histories = module_histories(commits, sources, settings.known_agents, team.person)
        estimates = {
            path: estimate(h, team.people, request.now, params) for path, h in histories.items()
        }
        measured = measure(request.attempts, request.now, params)
        lines = {path: count_code_lines(text) for path, text in sources.items()}
        critical = {path for path in sources if matches_any(path, settings.critical_paths)}
        graph = import_graph(request.repo, sources, settings.sources)
        changes = {path: churn(h, request.now, params) for path, h in histories.items()}
        assessed = assess(
            lines, estimates, _within(measured, sources), critical, fan_in_by_path(graph), changes
        )
        return assessed, histories, graph

    def _layer(
        self,
        request: ReportRequest,
        commits: Sequence[AuthoredCommit],
        team: _Team,
        sources: Mapping[str, str],
        today: tuple[tuple[Assessment, ...], dict[str, ModuleHistory], dict[str, frozenset[str]]],
        params: ModelParams,
    ) -> AreaLayer:
        assessed, histories, graph = today
        settings = request.settings
        pyproject = self._history.texts(request.repo, "HEAD", [_PYPROJECT]).get(_PYPROJECT)
        return build_area_layer(
            LayerInputs(
                sources=sources,
                roots=import_roots(request.repo, settings.sources),
                declared=settings.areas,
                critical_paths=settings.critical_paths,
                not_critical=settings.not_critical,
                assessments={a.path: a for a in assessed},
                histories=histories,
                team=team.people,
                attempts=request.attempts,
                graph=graph,
                commits=commits,
                known_agents=settings.known_agents,
                now=request.now,
                params=params,
                pyproject=pyproject,
                past=self._past(request, commits, team, params),
                person=team.person,
            )
        )

    def _past(
        self,
        request: ReportRequest,
        commits: Sequence[AuthoredCommit],
        team: _Team,
        params: ModelParams,
    ) -> dict[str, Assessment] | None:
        """The assessments of the tree at T3, three monthly samples ago (12.12)."""
        when = monthly_samples(request.now)[-4]
        before = [commit for commit in commits if commit.authored_at <= when]
        if not before:
            return None
        sources = self._modules(request.repo, before[-1].sha, request.settings)
        assessed = self._assess(request, before, team, sources, when, params)
        return {a.path: a for a in assessed}

    def _team(
        self, request: ReportRequest, commits: Sequence[AuthoredCommit], params: ModelParams
    ) -> _Team:
        person = person_key(request.members or ())
        if request.members is not None:
            return _Team(frozenset(f"team:{i}" for i in range(len(request.members))), person)
        agents = request.settings.known_agents
        return _Team(recent_people(commits, request.now, params, agents, person), person)

    def _modules(self, repo: Path, ref: str, settings: ReportSettings) -> dict[str, str]:
        """The modules of ``ref`` with their text.

        Python files under the sources, neither tests nor excluded, with a line of code.
        """
        python = [
            path
            for path in self._history.files(repo, ref)
            if path.endswith(_PYTHON) and any(is_within(path, s) for s in settings.sources)
        ]
        texts = self._history.texts(repo, ref, python)
        lines = {path: count_code_lines(text) for path, text in texts.items()}
        excluded = [path for path in lines if matches_any(path, settings.exclude)]
        chosen = candidate_modules(lines.items(), settings.test_paths, excluded)
        return {path: texts[path] for path in chosen if lines[path] > 0}

    def _assess(
        self,
        request: ReportRequest,
        commits: Sequence[AuthoredCommit],
        team: _Team,
        sources: Mapping[str, str],
        when: datetime,
        params: ModelParams,
    ) -> tuple[Assessment, ...]:
        """The states of a past tree, for the curve: no importance needed."""
        known = [commit for commit in commits if commit.authored_at <= when]
        histories = module_histories(known, sources, request.settings.known_agents, team.person)
        estimates = {path: estimate(h, team.people, when, params) for path, h in histories.items()}
        measured = measure(request.attempts, when, params)
        lines = {path: count_code_lines(text) for path, text in sources.items()}
        return assess(lines, estimates, _within(measured, sources), set(), {}, {})

    def _share_at(
        self,
        request: ReportRequest,
        commits: Sequence[AuthoredCommit],
        team: _Team,
        when: datetime,
        params: ModelParams,
    ) -> float | None:
        """The share of well-known lines in the tree of the last commit before ``when``."""
        before = [commit for commit in commits if commit.authored_at <= when]
        if not before:
            return None
        sources = self._modules(request.repo, before[-1].sha, request.settings)
        assessed = self._assess(request, before, team, sources, when, params)
        return well_known_share(assessed)


def drill_attempts(exercise: ExerciseFile, timelines: Iterable[Timeline]) -> tuple[Attempt, ...]:
    """The attempts the measurement counts from one drill (knowledge-model.md, 4.1).

    Only change requests count; attempts not judged are left out, and so is every attempt of a
    participant whose end survey says an assistant was used, as the survey promises.
    """
    if exercise.type is not ExerciseType.CHANGE_REQUEST:
        return ()
    attempts = []
    for timeline in timelines:
        if timeline.survey is not None and timeline.survey.assistant:
            continue
        for judgment in timeline.judgments:
            record = judgment.record
            if record.outcome is VerdictOutcome.NOT_JUDGED:
                continue
            spent = judgment.exercise_time
            attempts.append(
                Attempt(
                    module=exercise.module,
                    person=timeline.login.lower(),
                    exercise=exercise.id,
                    passed=record.outcome is VerdictOutcome.PASSED,
                    judged_at=record.judged_at,
                    minutes=None if spent is None else round(spent / _MINUTE),
                    title=exercise.title,
                )
            )
    return tuple(attempts)


def _within(
    measured: Mapping[str, Measurement], modules: Collection[str]
) -> dict[str, Measurement]:
    """Measurements of the modules that exist in the tree being assessed."""
    return {path: value for path, value in measured.items() if path in modules}
