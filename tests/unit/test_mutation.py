import ast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ukemi.domain.mutation import MutationError, MutationOperator, apply_mutation, find_sites

SAMPLES = [
    "def f(a, b):\n    if a < b and b != 0:\n        return a\n    return b\n",
    "def g(items):\n    if not items:\n        return []\n    out = []\n    for i in range(len(items)):\n        out.append(items[i])\n    return out[1:-1]\n",
    "def h(x):\n    y = x[:3] if(x) else x[2:]\n    while True:\n        return y or False\n",
    "class C:\n    def m(self, n):\n        if(n >= 1):\n            return range(0, n, 2)\n        return 1 if n == 0 else 0\n",
    "def k(n):\n    total = 0\n    for i in range(n):\n        total = total + i\n    return total\n",
]


def mutated(source, operator, variant=None):
    sites = [
        s
        for s in find_sites(source)
        if s.operator is operator and (variant is None or s.variant == variant)
    ]
    assert sites, f"no {operator} site"
    return apply_mutation(source, sites[0])


def test_comparison_swap():
    assert "a <= b" in mutated(SAMPLES[0], MutationOperator.COMPARISON_SWAP)


def test_boolean_swap():
    assert "a < b or b != 0" in mutated(SAMPLES[0], MutationOperator.BOOLEAN_SWAP)


def test_negated_condition_and_double_negation():
    assert "if not (a < b and b != 0):" in mutated(SAMPLES[0], MutationOperator.NEGATED_CONDITION)
    assert "if items:" in mutated(SAMPLES[1], MutationOperator.NEGATED_CONDITION)


def test_negating_a_parenthesized_if_keeps_a_space():
    out = mutated(SAMPLES[3], MutationOperator.NEGATED_CONDITION)
    assert "if not (n >= 1):" in out
    ast.parse(out)


def test_removed_guard():
    out = mutated(SAMPLES[1], MutationOperator.REMOVED_GUARD)
    assert "if not items" not in out
    assert "return []" not in out


def test_last_statement_is_never_a_removable_guard():
    source = "def f(x):\n    y = 1\n    if x:\n        return y\n"
    assert not [s for s in find_sites(source) if s.operator is MutationOperator.REMOVED_GUARD]


def test_off_by_one_on_range_and_slices():
    assert "range(len(items) - 1)" in mutated(SAMPLES[1], MutationOperator.OFF_BY_ONE, "stop")
    assert "out[2:-1]" in mutated(SAMPLES[1], MutationOperator.OFF_BY_ONE, "lower")
    assert "out[1:-2]" in mutated(SAMPLES[1], MutationOperator.OFF_BY_ONE, "upper")
    assert "range(0, n - 1, 2)" in mutated(SAMPLES[3], MutationOperator.OFF_BY_ONE, "stop")


def test_constant_flip():
    assert "total = 1" in mutated(SAMPLES[4], MutationOperator.CONSTANT_FLIP)
    flips = [
        apply_mutation(SAMPLES[2], s)
        for s in find_sites(SAMPLES[2])
        if s.operator is MutationOperator.CONSTANT_FLIP
    ]
    assert any("while False" in out for out in flips)


def test_coverage_filter_keeps_only_covered_lines():
    covered = frozenset({2})
    assert {s.line for s in find_sites(SAMPLES[0], covered)} == {2}
    assert find_sites(SAMPLES[0], frozenset()) == ()


def test_sites_are_sorted_and_stable():
    assert find_sites(SAMPLES[1]) == find_sites(SAMPLES[1])
    assert list(find_sites(SAMPLES[1])) == sorted(find_sites(SAMPLES[1]))


def test_unknown_site_and_bad_source_raise():
    site = find_sites(SAMPLES[0])[0]
    with pytest.raises(MutationError):
        apply_mutation("x = 1\n", site)
    with pytest.raises(MutationError):
        find_sites("def (:\n")


def test_only_one_hunk_changes():
    for site in find_sites(SAMPLES[4]):
        out = apply_mutation(SAMPLES[4], site)
        changed = [
            a for a, b in zip(SAMPLES[4].splitlines(), out.splitlines(), strict=False) if a != b
        ]
        assert len(changed) <= 1 or site.operator is MutationOperator.REMOVED_GUARD


@settings(max_examples=60)
@given(st.sampled_from(SAMPLES), st.data())
def test_every_mutant_parses_and_differs(source, data):
    sites = find_sites(source)
    site = data.draw(st.sampled_from(sites))
    out = apply_mutation(source, site)
    ast.parse(out)
    assert out != source
