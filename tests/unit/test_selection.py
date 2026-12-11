import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ukemi.domain import selection
from ukemi.domain.models import ModuleFacts


def facts(path="src/a.py", **overrides):
    values = {
        "path": path,
        "lines": 100,
        "coverage": 0.8,
        "covering_tests": frozenset({"t1", "t2", "t3"}),
        "fan_in": 2,
        "churn_90d": 3,
        "agent_share": 0.5,
        "human_touch_30d": False,
        "critical": False,
    }
    values.update(overrides)
    return ModuleFacts(**values)


def test_eligible_module_has_no_reason():
    assert selection.ineligibility_reasons(facts(), frozenset(), selection.EligibilityRules()) == ()


def test_every_ineligibility_reason():
    bad = facts(coverage=0.4, covering_tests=frozenset({"t"}), lines=10)
    reasons = selection.ineligibility_reasons(
        bad, frozenset({"src/a.py"}), selection.EligibilityRules()
    )
    assert reasons == ("low_coverage", "too_few_covering_tests", "too_small", "cooldown")
    assert selection.ineligibility_reasons(
        facts(lines=801), frozenset(), selection.EligibilityRules()
    ) == ("too_large",)


def test_boundaries_are_inclusive():
    edge = facts(coverage=0.5, lines=30)
    assert selection.profile(edge, frozenset()).eligible
    assert selection.profile(facts(lines=800), frozenset()).eligible


def test_score_formula():
    f = facts(critical=True, agent_share=1.0, human_touch_30d=False, fan_in=0)
    assert selection.score(f) == pytest.approx(3 * 1.5 * 1.5 * math.log(2))


def test_score_prefers_untouched_agent_written_critical_modules():
    base = selection.score(facts())
    assert selection.score(facts(critical=True)) > base
    assert selection.score(facts(agent_share=0.9)) > base
    assert selection.score(facts(human_touch_30d=True)) < base
    assert selection.score(facts(fan_in=10)) > base


def test_ineligible_profile_scores_zero():
    assert selection.profile(facts(lines=1), frozenset()).score == 0.0


def test_draw_returns_none_without_eligible_module():
    assert selection.draw([selection.profile(facts(lines=1), frozenset())], 0.5) is None


def test_draw_rejects_u_outside_unit_interval():
    with pytest.raises(ValueError, match="u must be"):
        selection.draw([], 1.0)


def test_draw_is_proportional_to_score():
    low = selection.profile(facts("src/a.py", fan_in=0), frozenset())
    high = selection.profile(facts("src/b.py", critical=True, fan_in=0), frozenset())
    share_low = low.score / (low.score + high.score)
    assert selection.draw([high, low], share_low * 0.99).path == "src/a.py"
    assert selection.draw([high, low], share_low * 1.01).path == "src/b.py"


profiles_strategy = st.lists(
    st.builds(
        lambda i, crit, share, touch, fan: selection.profile(
            facts(
                f"src/m{i}.py", critical=crit, agent_share=share, human_touch_30d=touch, fan_in=fan
            ),
            frozenset(),
        ),
        st.integers(0, 50),
        st.booleans(),
        st.floats(0, 1),
        st.booleans(),
        st.integers(0, 100),
    ),
    min_size=1,
    max_size=10,
    unique_by=lambda p: p.path,
)


@given(profiles_strategy, st.floats(0, 1, exclude_max=True))
def test_draw_is_deterministic_and_order_independent(profiles, u):
    first = selection.draw(profiles, u)
    assert first is not None
    assert first.eligible
    assert selection.draw(list(reversed(profiles)), u) == first


def test_seed_and_exercise_id():
    seed = selection.seed_string("acme/billing", 2026, 51, 0)
    assert seed == "acme/billing:2026-W51:0"
    assert selection.seed_string("a/b", 2027, 1, 2) == "a/b:2027-W01:2"
    assert selection.seed_int(seed) == selection.seed_int(seed)
    assert selection.seed_int(seed) != selection.seed_int("acme/billing:2026-W51:1")
    exercise_id = selection.exercise_id(seed, "src/payments/refunds.py", 2026, 51, "0" * 32)
    assert exercise_id.startswith("2026-W51-")
    assert len(exercise_id) == len("2026-W51-a1b2")
    assert selection.derived_seed(seed, "x") != selection.derived_seed(seed, "y")


def test_two_generations_of_one_draw_have_two_ids():
    # Same repository, week, draw and module: before Q-33 both had the same id.
    seed, module = selection.seed_string("acme/boltons", 2026, 50, 0), "boltons/iterutils.py"
    first, second = (selection.exercise_id(seed, module, 2026, 50, n) for n in ("a" * 32, "b" * 32))
    assert first != second
    assert first.startswith("2026-W50-")
    assert selection.exercise_id(seed, module, 2026, 50, "a" * 32) == first
