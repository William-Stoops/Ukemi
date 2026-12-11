"""Areas: declared ones first, then the default rule (knowledge-model.md, 12.1)."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from ukemi.domain.areas import Area, DeclaredArea, Shadowed, assign_areas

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
