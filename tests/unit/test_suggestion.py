"""Which areas must not fail (knowledge-model.md, 12.8 and 12.9)."""

from __future__ import annotations

import pytest

from ukemi.domain.areas import Area
from ukemi.domain.signals import EntryKind
from ukemi.domain.suggestion import (
    AreaFacts,
    Category,
    Signal,
    Status,
    area_edges,
    dependents_threshold,
    judge,
    shared_libraries,
    signals_of,
    touched,
)

CATALOGUE = (
    Category("payments", "Payment services", ("stripe",)),
    Category("database", "Database", ("psycopg", "django.db", "sqlite3")),
)


def test_an_area_touches_a_category_by_an_import_name_or_its_submodules():
    assert touched(["stripe", "psycopg.rows", "django.db.models", "json"], CATALOGUE) == (
        ("Payment services", ("stripe",)),
        ("Database", ("django.db", "psycopg")),
    )
    assert touched(["stripefoo", "django.dbx", "django"], CATALOGUE) == ()


def area(key, *modules):
    return Area(key, key.strip("/").title(), key, key.strip("/"), modules, (f"{key}**",))


AREAS = (
    area("api/", "api/routes.py"),
    area("routing/", "routing/matcher.py"),
    area("ledger/", "ledger/book.py"),
    area("shared/", "shared/money.py"),
    area("reports/", "reports/monthly.py"),
)
GRAPH = {
    "api/routes.py": frozenset({"routing/matcher.py", "shared/money.py"}),
    "routing/matcher.py": frozenset({"ledger/book.py", "shared/money.py", "routing/matcher.py"}),
    "ledger/book.py": frozenset({"shared/money.py"}),
    "reports/monthly.py": frozenset({"shared/money.py", "ledger/book.py"}),
}


def test_areas_link_by_their_modules_imports_and_a_shared_library_is_set_apart():
    edges = area_edges(AREAS, GRAPH)
    assert ("routing/", "ledger/") in edges
    assert ("routing/", "routing/") not in edges
    keys = [a.key for a in AREAS]
    assert shared_libraries(keys, edges) == {"shared/"}  # imported by 4 of the 4 others
    assert shared_libraries(keys[:3], edges) == frozenset()  # fewer than 4 areas


@pytest.mark.parametrize(
    ("dependents", "threshold"),
    [([], 5), ([0, 1, 2, 3], 5), ([1, 2, 30, 40], 30), ([10, 10, 10, 50], 10)],
)
def test_many_dependents_means_at_least_5_and_the_75th_percentile(dependents, threshold):
    assert dependents_threshold(dependents) == threshold


def facts(
    *, lines=100, dependents=0, fixes=0, touches=(), kinds=frozenset(), called=False, shared=False
):
    return AreaFacts(lines, dependents, fixes, touches, kinds, called, shared)


def test_each_signal_has_its_rule():
    assert signals_of(facts(dependents=7), 7) == {Signal.MANY_DEPENDENTS}
    assert signals_of(facts(fixes=2), 5) == {Signal.BREAKS_OFTEN}
    assert signals_of(facts(touches=(("Database", ("psycopg",)),)), 5) == {Signal.OUTSIDE}
    assert signals_of(facts(kinds=frozenset({EntryKind.HTTP})), 5) == {Signal.REQUESTS}
    assert signals_of(facts(called=True), 5) == {Signal.REQUESTS}
    assert signals_of(facts(called=True, shared=True), 5) == frozenset()  # never a shared library
    assert signals_of(facts(dependents=4, fixes=1), 5) == frozenset()


def test_critical_paths_confirm_not_critical_dismisses_and_two_signals_suggest():
    two = facts(fixes=3, touches=(("Database", ("psycopg",)),))
    every = {a.key: two for a in AREAS}
    judged = judge(AREAS, every, critical_paths=("routing/**",), not_critical=("reports/**",))
    assert judged["routing/"].status is Status.CONFIRMED
    assert judged["reports/"].status is Status.DISMISSED
    assert judged["api/"].status is Status.SUGGESTED
    assert judged["api/"].signals == {Signal.BREAKS_OFTEN, Signal.OUTSIDE}


def test_at_most_5_areas_are_suggested_the_strongest_first():
    many = [area(f"a{i}/", f"a{i}/m.py") for i in range(7)]
    strength = {
        "a0/": facts(fixes=2, touches=(("Database", ("x",)),), kinds=frozenset({EntryKind.CLI})),
        **{f"a{i}/": facts(fixes=2, touches=(("Database", ("x",)),), lines=i) for i in range(1, 7)},
    }
    judged = judge(many, strength, (), ())
    suggested = {key for key, j in judged.items() if j.status is Status.SUGGESTED}
    # a0 has 3 signals; then the most lines among those with 2.
    assert suggested == {"a0/", "a6/", "a5/", "a4/", "a3/"}
    assert (judged["a2/"].status, judged["a1/"].status) == (Status.NONE, Status.NONE)
