"""Eligibility, score and seeded draw of the module of the week (spec 7.1, steps 6 to 8).

Randomness is handed in as a number in [0, 1): the same seed gives the same module.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.domain.models import ModuleFacts, ModuleProfile

if TYPE_CHECKING:
    from collections.abc import Iterable

MIN_COVERAGE: Final = 0.5
MIN_COVERING_TESTS: Final = 3
MIN_LINES: Final = 30
MAX_LINES: Final = 800


@dataclass(frozen=True, slots=True)
class EligibilityRules:
    """Thresholds of spec 7.1, step 6; overridable for tests and the bench."""

    min_coverage: float = MIN_COVERAGE
    min_covering_tests: int = MIN_COVERING_TESTS
    min_lines: int = MIN_LINES
    max_lines: int = MAX_LINES


def ineligibility_reasons(
    facts: ModuleFacts, recently_selected: frozenset[str], rules: EligibilityRules
) -> tuple[str, ...]:
    """List why a module cannot host an exercise this week; empty means eligible.

    Args:
        facts: Measured facts of the module.
        recently_selected: Modules selected within the cooldown period.
        rules: Thresholds.

    Returns:
        Stable reason codes, in a fixed order.
    """
    reasons: list[str] = []
    if facts.coverage < rules.min_coverage:
        reasons.append("low_coverage")
    if len(facts.covering_tests) < rules.min_covering_tests:
        reasons.append("too_few_covering_tests")
    if facts.lines < rules.min_lines:
        reasons.append("too_small")
    if facts.lines > rules.max_lines:
        reasons.append("too_large")
    if facts.path in recently_selected:
        reasons.append("cooldown")
    return tuple(reasons)


def score(facts: ModuleFacts) -> float:
    """Selection weight: critical, agent-written, untouched and widely used modules first.

    ``score = (1 + 2c) x (0.5 + a) x (1.5 - h) x ln(2 + f)`` with c = critical, a = agent
    share, h = human touch in 30 days, f = fan-in. Always strictly positive.
    """
    critical = 1.0 if facts.critical else 0.0
    human = 1.0 if facts.human_touch_30d else 0.0
    return (
        (1.0 + 2.0 * critical)
        * (0.5 + facts.agent_share)
        * (1.5 - human)
        * math.log(2.0 + facts.fan_in)
    )


def profile(
    facts: ModuleFacts,
    recently_selected: frozenset[str],
    rules: EligibilityRules | None = None,
) -> ModuleProfile:
    """Combine facts, eligibility and score into a profile."""
    reasons = ineligibility_reasons(facts, recently_selected, rules or EligibilityRules())
    return ModuleProfile(
        facts=facts,
        eligible=not reasons,
        ineligibility_reasons=reasons,
        score=score(facts) if not reasons else 0.0,
    )


def draw(profiles: Iterable[ModuleProfile], u: float) -> ModuleProfile | None:
    """Pick one eligible module with probability proportional to its score.

    Args:
        profiles: All profiles; ineligible ones are ignored.
        u: A number in [0, 1) from the seeded generator.

    Returns:
        The chosen profile, or None when no module is eligible.

    Raises:
        ValueError: ``u`` is outside [0, 1).
    """
    if not 0.0 <= u < 1.0:
        raise ValueError(f"u must be in [0, 1), got {u}")
    eligible = sorted((p for p in profiles if p.eligible), key=lambda p: p.path)
    total = math.fsum(p.score for p in eligible)
    if not eligible or total <= 0.0:
        return None
    target = u * total
    cumulative = 0.0
    for candidate in eligible:
        cumulative += candidate.score
        if target < cumulative:
            return candidate
    return eligible[-1]


def seed_string(repository: str, iso_year: int, iso_week: int, run_index: int) -> str:
    """Return the seed text ``<owner/repo>:<ISO year>-W<ISO week>:<run index>``."""
    return f"{repository}:{iso_year}-W{iso_week:02d}:{run_index}"


def seed_int(seed: str) -> int:
    """Turn a seed text into the integer that seeds ``random.Random`` (sha256, big-endian)."""
    return int.from_bytes(hashlib.sha256(seed.encode()).digest(), "big")


def derived_seed(seed: str, purpose: str) -> int:
    """Seed for a secondary random stream (for example the order of mutation sites)."""
    return seed_int(f"{seed}|{purpose}")


def exercise_id(seed: str, module_path: str, iso_year: int, iso_week: int, nonce: str) -> str:
    """Return ``<ISO year>-W<ISO week>-<first 4 hex of sha256(seed + module path + nonce)>``.

    ``nonce`` is drawn at random for each generation (Q-33): the seed and the module alone
    gave two exercises of one repository, week and draw the same id, and an answer to the
    first could then be judged against the second.
    """
    digest = hashlib.sha256((seed + module_path + nonce).encode()).hexdigest()
    return f"{iso_year}-W{iso_week:02d}-{digest[:4]}"
