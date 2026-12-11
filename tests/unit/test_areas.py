"""Areas: declared ones first, then the default rule (knowledge-model.md, 12.1)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ukemi.domain.areas import (
    Area,
    AreaInputs,
    DeclaredArea,
    Shadowed,
    area_figures,
    assign_areas,
)
from ukemi.domain.authorship import AuthoredCommit, ChangeKind, FileChange
from ukemi.domain.knowledge import Estimate, ModelParams, State, module_histories
from ukemi.domain.measurement import Attempt
from ukemi.domain.priority import Assessment, Source

AGENTS = ("Claude", "Copilot", "Cursor", "Codex", "Devin")

DESK = (
    "src/desk/routing/matcher.py",
    "src/desk/routing/order_book/levels.py",
    "src/desk/risk/limits.py",
    "src/desk/market_data/feeds.py",
    "src/desk/cli.py",
    "src/desk/__init__.py",
)


def test_one_top_level_package_gives_its_folders_and_its_modules():
    areas = assign_areas(DESK, ("src",)).areas
    assert areas == (
        Area("src/desk/__init__.py", "__init__.py", "__init__.py", "init-py",
             ("src/desk/__init__.py",), ("src/desk/__init__.py",)),
        Area("src/desk/cli.py", "cli.py", "cli.py", "cli-py", ("src/desk/cli.py",), ("src/desk/cli.py",)),
        Area("src/desk/market_data/", "Market data", "market_data/", "market-data",
             ("src/desk/market_data/feeds.py",), ("src/desk/market_data/**",)),
        Area("src/desk/risk/", "Risk", "risk/", "risk", ("src/desk/risk/limits.py",), ("src/desk/risk/**",)),
        Area("src/desk/routing/", "Routing", "routing/", "routing",
             ("src/desk/routing/matcher.py", "src/desk/routing/order_book/levels.py"),
             ("src/desk/routing/**",)),
    )  # fmt: skip


def test_a_flat_library_gives_one_area_per_module():
    areas = assign_areas(["boltons/iterutils.py", "boltons/strutils.py"], (".",)).areas
    assert [(a.key, a.name, a.display_path) for a in areas] == [
        ("boltons/iterutils.py", "iterutils.py", "iterutils.py"),
        ("boltons/strutils.py", "strutils.py", "strutils.py"),
    ]


def test_several_top_level_packages_give_one_area_each():
    areas = assign_areas(["api/routes.py", "core/money/rates.py", "manage.py"], (".",)).areas
    assert [(a.key, a.name, a.display_path) for a in areas] == [
        ("api/", "Api", "api/"),
        ("core/", "Core", "core/"),
        ("manage.py", "manage.py", "manage.py"),
    ]


def test_a_module_belongs_to_the_first_declared_area_that_covers_it():
    declared = (
        DeclaredArea("Risk checks", ("src/desk/risk/**", "src/desk/cli.py")),
        DeclaredArea("Order routing", ("src/desk/routing/**", "src/desk/cli.py")),
        DeclaredArea("Payments", ("src/desk/payments/**",)),
    )
    result = assign_areas(DESK, ("src",), declared)
    named = {area.name: area for area in result.areas}
    assert named["Risk checks"].modules == ("src/desk/cli.py", "src/desk/risk/limits.py")
    assert (named["Risk checks"].key, named["Risk checks"].display_path) == ("src/desk/", "desk/")
    assert named["Risk checks"].globs == (
        "src/desk/risk/**",
        "src/desk/cli.py",
    )  # never src/desk/**
    assert named["Order routing"].display_path == "routing/"
    assert result.unmatched == ("Payments",)
    assert result.shadowed == (Shadowed("Order routing", "src/desk/cli.py", "Risk checks"),)
    assert set(named) == {"Risk checks", "Order routing", "Market data", "__init__.py"}


def test_names_read_well_in_a_sentence():
    def area(name):
        return Area("k/", name, "k/", "k", (), ())

    assert area("Order routing").in_sentence == "order routing"
    assert area("Ledger 2").in_sentence == "ledger 2"
    assert area("API gateway").in_sentence == "API gateway"
    assert area("cli.py").in_sentence == "cli.py"


def test_slugs_stay_distinct():
    declared = (DeclaredArea("Order routing!", ("a/**",)), DeclaredArea("order-routing", ("b/**",)))
    areas = assign_areas(["a/x.py", "b/y.py"], (".",), declared).areas
    assert [a.slug for a in areas] == ["order-routing", "order-routing-2"]


paths = st.lists(
    st.lists(st.sampled_from(["src", "desk", "core", "x.py", "y.py"]), min_size=1, max_size=4).map(
        lambda parts: "/".join([*parts[:-1], parts[-1] + ".py"])
    ),
    min_size=1,
    max_size=30,
    unique=True,
)


@given(
    paths, st.lists(st.sampled_from(["src/**", "**/core/**", "x.py.py", "desk/*.py"]), max_size=3)
)
def test_every_module_is_in_exactly_one_area(modules, globs):
    declared = tuple(DeclaredArea(f"Area {i}", (glob,)) for i, glob in enumerate(globs))
    areas = assign_areas(modules, (".", "src"), declared).areas
    placed = [module for area in areas for module in area.modules]
    assert sorted(placed) == sorted(modules)
    assert len({area.slug for area in areas}) == len(areas)


# The figures of an area (knowledge-model.md, 12.2), on a scripted history.

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
CLAUDE = "Claude <noreply@anthropic.com>"


def commit(days, who, path, kind, added, *, trailer=None, notes=None):
    change = FileChange(path, kind, added, 0)
    co = (trailer,) if trailer else ()
    return AuthoredCommit(
        f"c{days}{who}", NOW - timedelta(days=days), who, f"{who}@x.io", co, (change,), notes
    )


COMMITS = (
    commit(400, "alice", "pkg/a.py", ChangeKind.ADDED, 10),  # before the AI window
    commit(100, "bob", "pkg/a.py", ChangeKind.MODIFIED, 6, trailer=CLAUDE),
    commit(50, "carol", "pkg/b.py", ChangeKind.ADDED, 4, notes={"pkg/b.py": 3}),
    commit(10, "dave", "other/c.py", ChangeKind.ADDED, 8),
)
AREA = Area("pkg/", "Pkg", "pkg/", "pkg", ("pkg/a.py", "pkg/b.py"), ("pkg/**",))


def assessment(path, lines, state, source, churn=0):
    return Assessment(
        path, lines, state, source, Estimate(state, 0, 0, None, 0), None, False, 0, churn, 0.0, 0.0
    )


def inputs(assessments, attempts=()):
    modules = ("pkg/a.py", "pkg/b.py", "other/c.py")
    histories = module_histories(COMMITS, modules, AGENTS, lambda _name, email: email)
    return AreaInputs(
        assessments={a.path: a for a in assessments},
        histories=histories,
        team=frozenset({"carol@x.io", "dave@x.io"}),
        attempts=tuple(attempts),
        graph={"other/c.py": frozenset({"pkg/a.py"}), "pkg/b.py": frozenset({"pkg/a.py"})},
        commits=COMMITS,
        known_agents=AGENTS,
        now=NOW,
        params=ModelParams(),
    )


def test_the_figures_of_an_area_come_from_its_modules():
    drilled = [
        Attempt("pkg/a.py", "x", "e1", True, NOW - timedelta(days=20), 30),
        Attempt("other/c.py", "x", "e2", True, NOW - timedelta(days=5), 30),
    ]
    figures = area_figures(
        AREA,
        inputs(
            [
                assessment("pkg/a.py", 100, State.FRAGILE, Source.MEASURED, churn=2),
                assessment("pkg/b.py", 50, State.NOBODY_KNOWS, Source.ESTIMATED, churn=1),
                assessment("other/c.py", 80, State.WELL_KNOWN, Source.ESTIMATED),
            ],
            drilled,
        ),
    )
    assert figures.lines == 150
    assert figures.code_by_state == (
        (State.FRAGILE, Source.MEASURED, 100),
        (State.NOBODY_KNOWS, Source.ESTIMATED, 50),
    )
    assert (figures.state, figures.state_measured) == (State.FRAGILE, True)
    assert figures.ai_share == pytest.approx(9 / 10)  # bob's 6 by trailer, 3 of carol's 4 by note
    assert figures.last_drill == NOW - timedelta(days=20)
    assert (figures.dependents, figures.churn_90) == (1, 3)  # pkg/b.py is inside the area
    assert (figures.main_authors, figures.former_authors) == (1, 1)  # alice, no longer here
    assert figures.former_last_change == NOW - timedelta(days=400)


def test_on_a_tie_the_area_takes_the_worse_state_and_without_change_no_ai_share():
    figures = area_figures(
        Area("q/", "Q", "q/", "q", ("q/x.py", "q/y.py"), ("q/**",)),
        AreaInputs(
            assessments={
                "q/x.py": assessment("q/x.py", 50, State.FRAGILE, Source.ESTIMATED),
                "q/y.py": assessment("q/y.py", 50, State.BARELY_KNOWN, Source.MEASURED),
            },
            histories=module_histories((), ("q/x.py", "q/y.py"), AGENTS, lambda _n, e: e),
            team=frozenset(),
            attempts=(),
            graph={},
            commits=(),
            known_agents=AGENTS,
            now=NOW,
            params=ModelParams(),
        ),
    )
    assert (figures.state, figures.state_measured) == (State.BARELY_KNOWN, True)
    assert (figures.ai_share, figures.last_drill, figures.former_last_change) == (None, None, None)
