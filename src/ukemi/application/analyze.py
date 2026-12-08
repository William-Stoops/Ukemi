"""``ukemi analyze``: the state of the repository and the module of the week (spec 7.1)."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final

from ukemi.contracts.analysis import AnalysisFile, Draw, ModuleEntry, SuiteSummary
from ukemi.domain import profiling, selection
from ukemi.domain.errors import NotEligibleError
from ukemi.domain.models import (
    ModuleFacts,
    ModuleProfile,
    RepoSnapshot,
    TestInventory,
    TestOutcome,
    TestRunResult,
)
from ukemi.domain.paths import is_within, matches_any
from ukemi.ports.tests import PytestRequest

if TYPE_CHECKING:
    from collections.abc import Mapping

    from ukemi.config import UkemiConfig
    from ukemi.ports.clock import Clock, RandomSource
    from ukemi.ports.tests import (
        FileCoverage,
        PreparedEnvironment,
        TestEnvironmentFactory,
        TestRunner,
    )
    from ukemi.ports.vcs import Vcs

MAX_FLAKY_SHARE: Final = 0.05
_ROUND: Final = 4


@dataclass(frozen=True, slots=True)
class AnalyzeRequest:
    """Inputs of one analysis.

    Attributes:
        repo: Product repository (working copy) on disk.
        config: Parsed ``.ukemi.yml``.
        repository: ``owner/name`` used in the seed.
        iso_year: ISO year of the run.
        iso_week: ISO week of the run.
        run_index: 0 for the scheduled run; increments for manual reruns.
        recently_selected: Modules selected within ``module_cooldown_weeks``.
    """

    repo: Path
    config: UkemiConfig
    repository: str
    iso_year: int
    iso_week: int
    run_index: int = 0
    recently_selected: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class Analysis:
    """Result of an analysis, with what generation needs to continue in the same tree."""

    snapshot: RepoSnapshot
    inventory: TestInventory
    profiles: tuple[ModuleProfile, ...]
    seed: str
    chosen: ModuleProfile | None
    coverage: Mapping[str, FileCoverage]
    tree: Path
    tracked_files: tuple[str, ...]
    environment: PreparedEnvironment
    created_at: datetime
    imports: Mapping[str, frozenset[str]] = field(default_factory=dict)

    def to_contract(self) -> AnalysisFile:
        """Convert to the ``analysis.json`` format; deterministic apart from timestamps."""
        return AnalysisFile(
            repository=self.snapshot.repository,
            commit=self.snapshot.commit,
            created_at=self.created_at,
            python=self.snapshot.python,
            suite=SuiteSummary(
                tests=len(self.inventory.test_ids),
                duration_s=round(self.inventory.duration_s, 1),
                flaky=tuple(sorted(self.inventory.flaky)),
            ),
            modules=tuple(_entry(p) for p in self.profiles),
            draw=Draw(seed=self.seed, module=self.chosen.path if self.chosen else None),
        )


def _entry(profile: ModuleProfile) -> ModuleEntry:
    facts = profile.facts
    return ModuleEntry(
        path=facts.path,
        lines=facts.lines,
        coverage=round(facts.coverage, _ROUND),
        covering_tests=len(facts.covering_tests),
        fan_in=facts.fan_in,
        churn_90d=facts.churn_90d,
        agent_share=round(facts.agent_share, _ROUND),
        human_touch_30d=facts.human_touch_30d,
        critical=facts.critical,
        eligible=profile.eligible,
        ineligibility_reasons=profile.ineligibility_reasons,
        score=round(profile.score, _ROUND),
    )


def inventory_from_runs(first: TestRunResult, second: TestRunResult) -> TestInventory:
    """Compare two full runs: differing outcomes are flaky, failures in both make it red."""
    one = first.as_dict()
    two = second.as_dict()
    ids = sorted(set(one) | set(two))
    flaky = {t for t in ids if one.get(t) != two.get(t)}
    bad = {TestOutcome.FAILED, TestOutcome.ERROR}
    failing = {t for t in ids if t not in flaky and one.get(t) in bad}
    return TestInventory(tuple(ids), first.duration_s, frozenset(flaky), frozenset(failing))


def usable_inventory(first: TestRunResult, second: TestRunResult | None) -> TestInventory:
    """Check that the suite can host exercises and return its inventory (spec 7.1, step 2).

    The suite must fit the judge: a JUnit report larger than the judge accepts (5 MB, roughly
    the 5,000 tests of NFR-15) would make every verdict ``output_too_large``.

    Args:
        first: First full run.
        second: Second full run; None when the first one already disqualifies the suite.

    Raises:
        NotEligibleError: The suite times out, is too large for the judge, collects nothing,
            is red, or has more than 5% flaky tests.
    """
    if first.timed_out:
        raise NotEligibleError("the test suite exceeds tests.timeout_minutes")
    if first.output_too_large or second is None:
        raise NotEligibleError(
            "the JUnit report of the suite exceeds 5 MB: the repository has more tests than "
            "the judge supports (about 5,000, NFR-15)"
        )
    inventory = inventory_from_runs(first, second)
    if not inventory.test_ids:
        raise NotEligibleError("the test suite collected no test")
    if inventory.failing:
        raise NotEligibleError(
            f"the test suite is red: {len(inventory.failing)} tests fail in both runs"
        )
    if len(inventory.flaky) > MAX_FLAKY_SHARE * len(inventory.test_ids):
        raise NotEligibleError(
            f"{len(inventory.flaky)} of {len(inventory.test_ids)} tests are flaky (more than 5%)"
        )
    return inventory


class AnalyzeRepository:
    """Use case behind ``ukemi analyze``."""

    def __init__(
        self,
        vcs: Vcs,
        environments: TestEnvironmentFactory,
        runner: TestRunner,
        clock: Clock,
        random_source: RandomSource,
        work_root: Path,
    ) -> None:
        """Inject the ports; ``work_root`` is a private scratch directory."""
        self._vcs = vcs
        self._environments = environments
        self._runner = runner
        self._clock = clock
        self._random = random_source
        self._work_root = work_root

    def execute(self, request: AnalyzeRequest) -> Analysis:
        """Run the analysis.

        Raises:
            NotEligibleError: The suite is red, too flaky or too slow.
        """
        config = request.config
        head = self._vcs.head(request.repo)
        tree = Path(tempfile.mkdtemp(prefix="product-", dir=self._work_root))
        self._vcs.export_tree(request.repo, head.sha, tree)
        tracked = tuple(
            sorted(p.relative_to(tree).as_posix() for p in tree.rglob("*") if p.is_file())
        )
        env = self._environments.prepare(tree, config.python, config.install_argv)
        pytest_request = PytestRequest(
            (*config.pytest_args, *config.tests.paths), config.tests.timeout_minutes * 60.0
        )
        inventory = self._inventory(tree, env, pytest_request)
        coverage = self._runner.run_with_coverage(tree, env, pytest_request, config.sources).files
        snapshot = RepoSnapshot(request.repository, head.sha, head.committed_at, env.python_version)
        sources = _python_sources(tree, config.sources)
        graph = import_graph(tree, sources, config.sources)
        profiles = self._profiles(request, sources, graph, snapshot, inventory, coverage)
        seed = selection.seed_string(
            request.repository, request.iso_year, request.iso_week, request.run_index
        )
        u = self._random.stream(selection.seed_int(seed)).random()
        chosen = selection.draw(profiles, u)
        return Analysis(
            snapshot, inventory, profiles, seed, chosen, coverage, tree, tracked, env,
            self._clock.now(), graph,
        )  # fmt: skip

    def _inventory(
        self, tree: Path, env: PreparedEnvironment, request: PytestRequest
    ) -> TestInventory:
        first = self._runner.run(tree, env, request)
        second = (
            None
            if first.timed_out or first.output_too_large
            else self._runner.run(tree, env, request)
        )
        return usable_inventory(first, second)

    def _profiles(
        self,
        request: AnalyzeRequest,
        sources: Mapping[str, str],
        graph: Mapping[str, frozenset[str]],
        snapshot: RepoSnapshot,
        inventory: TestInventory,
        coverage: Mapping[str, FileCoverage],
    ) -> tuple[ModuleProfile, ...]:
        config = request.config
        excluded = [path for path in sources if matches_any(path, config.exclude)]
        modules = profiling.candidate_modules(
            ((path, profiling.count_code_lines(text)) for path, text in sources.items()),
            config.tests.paths,
            excluded,
        )
        fan_in = fan_in_by_path(graph)
        history = self._vcs.history(
            request.repo, snapshot.commit, snapshot.committed_at - profiling.CHURN_WINDOW
        )
        now = snapshot.committed_at
        churn = profiling.churn(history, modules, now)
        human = profiling.human_touched(history, modules, now, config.known_agents)
        agent_shares = self._agent_shares(request.repo, snapshot.commit, modules, config)
        usable = inventory.stable_ids
        profiles: list[ModuleProfile] = []
        for path in modules:
            file_coverage = coverage.get(path)
            contexts = file_coverage.contexts if file_coverage else {}
            statements = file_coverage.statements if file_coverage else 0
            executed = len(file_coverage.executed) if file_coverage else 0
            facts = ModuleFacts(
                path=path,
                lines=profiling.count_code_lines(sources[path]),
                coverage=min(1.0, executed / statements) if statements else 0.0,
                covering_tests=profiling.covering_tests(contexts, usable),
                fan_in=fan_in.get(path, 0),
                churn_90d=churn[path],
                agent_share=agent_shares[path],
                human_touch_30d=human[path],
                critical=matches_any(path, config.critical_paths),
            )
            profiles.append(selection.profile(facts, request.recently_selected))
        return tuple(profiles)

    def _agent_shares(
        self, repo: Path, commit: str, modules: tuple[str, ...], config: UkemiConfig
    ) -> dict[str, float]:
        blames = {path: self._vcs.blame(repo, commit, path) for path in modules}
        shas = {sha for line_shas in blames.values() for sha in line_shas}
        trailers = self._vcs.co_authors(repo, shas)
        agent_commits = frozenset(
            sha for sha, values in trailers.items()
            if profiling.is_agent_commit(values, config.known_agents)
        )  # fmt: skip
        return {path: profiling.agent_share(blames[path], agent_commits) for path in modules}


def _python_sources(tree: Path, sources: tuple[str, ...]) -> dict[str, str]:
    found: dict[str, str] = {}
    for source in sources:
        root = tree if source == "." else tree / source
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.py")):
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(tree).as_posix()
            if any(part.startswith(".") for part in relative.split("/")):
                continue
            found[relative] = path.read_text(encoding="utf-8", errors="replace")
    return found


def import_roots(tree: Path, sources: tuple[str, ...]) -> tuple[str, ...]:
    """Directories on ``sys.path``: a source that is itself a package contributes its parent."""
    roots: list[str] = []
    for source in sources:
        if source != "." and (tree / source / "__init__.py").is_file():
            parent = source.rpartition("/")[0]
            roots.append(parent or ".")
        else:
            roots.append(source)
    return tuple(dict.fromkeys(roots))


def import_graph(
    tree: Path, sources: Mapping[str, str], configured: tuple[str, ...]
) -> dict[str, frozenset[str]]:
    """For each source module path, the source module paths it imports (static, from ast)."""
    roots = import_roots(tree, configured)
    names: dict[str, profiling.ModuleName] = {}
    for path in sources:
        name = profiling.module_name(path, roots)
        if name is not None and any(is_within(path, s) for s in configured):
            names[path] = name
    imports = {
        names[path].dotted: profiling.imported_names(sources[path], names[path]) for path in names
    }
    paths = {name.dotted: path for path, name in names.items()}
    edges = profiling.import_edges(imports)
    return {
        paths[module]: frozenset(paths[target] for target in targets)
        for module, targets in edges.items()
    }


def fan_in_by_path(graph: Mapping[str, frozenset[str]]) -> dict[str, int]:
    """How many modules import each module, from an import graph of paths."""
    counts = dict.fromkeys(graph, 0)
    for targets in graph.values():
        for target in targets:
            counts[target] = counts.get(target, 0) + 1
    return counts
