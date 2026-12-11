"""Would an area hold if one person were missing (knowledge-model.md, 12.3 to 12.5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ukemi.domain.continuity import (
    MORE_THAN_THREE,
    Continuity,
    Verdict,
    continuity,
    key_authors,
    measured_well_known_share,
    proven_people,
    severity,
)
from ukemi.domain.knowledge import Contribution, Estimate, ModelParams, ModuleHistory, State
from ukemi.domain.measurement import Attempt
from ukemi.domain.priority import Assessment, Source

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
PARAMS = ModelParams()


def written_by(*people):
    """A module whose people made the same number of changes: each of them is an author."""
    contributions = {who: Contribution(False, 10, 1, NOW) for who in people}
    return ModuleHistory("m.py", (NOW,) * (10 * len(people)), contributions)


def tf(held, team):
    histories = {module: written_by(*people) for module, people in held.items()}
    return key_authors(tuple(held), histories, frozenset(team), PARAMS)


def test_key_authors_are_removed_until_most_modules_have_none_left():
    team = {"ann", "bo", "cy"}
    assert tf({"a.py": ("ann",)}, team) == 1
    assert tf({"a.py": ("ann", "bo")}, team) == 2  # one module: its authors on the team
    assert tf({"a.py": ("ann",), "b.py": ("ann",), "c.py": ("bo",), "d.py": ("cy",)}, team) == 2
    assert tf({"a.py": ("dan",), "b.py": ("dan",), "c.py": ("ann",)}, team) == 0  # dan left
    assert tf({"a.py": (), "b.py": ("ann",)}, team) == 1


def test_the_count_is_exact_where_the_greedy_estimate_says_the_area_holds():
    # 10 files: 4 without a team author, P alone on 2, Q and R together on 4. The greedy
    # estimate removes Q, then R, and gives 2; P's departure alone orphans 6 files of 10.
    held = {f"none{i}.py": () for i in range(4)}
    held |= {f"p{i}.py": ("p",) for i in range(2)}
    held |= {f"qr{i}.py": ("q", "r") for i in range(4)}
    assert tf(held, {"p", "q", "r"}) == 1


def test_beyond_3_the_count_is_more_than_3():
    four = {f"m{i}.py": ("ann", "bo", "cy", "dan") for i in range(3)}
    assert tf(four, {"ann", "bo", "cy", "dan"}) == MORE_THAN_THREE
    each = {f"{who}.py": (who,) for who in ("ann", "bo", "cy", "dan", "eve", "fay", "gil")}
    assert tf(each, set(each) | {"ann", "bo", "cy", "dan", "eve", "fay", "gil"}) == MORE_THAN_THREE


people = st.sampled_from(["ann", "bo", "cy", "dan", "eve"])
holdings = st.dictionaries(
    st.sampled_from(["a.py", "b.py", "c.py", "d.py", "e.py"]),
    st.frozensets(people, max_size=3),
    min_size=1,
)
TEAM = {"ann", "bo", "cy", "dan"}  # eve left


@given(holdings)
def test_key_authors_never_exceed_the_team_authors_of_the_area(held):
    on_team = {who for authors in held.values() for who in authors} & TEAM
    assert 0 <= tf(held, TEAM) <= len(on_team)
    assert tf(held, TEAM) <= MORE_THAN_THREE


@settings(max_examples=500)
@given(holdings, st.sampled_from(sorted(TEAM)), st.data())
def test_adding_a_team_author_never_lowers_the_key_authors(held, newcomer, data):
    module = data.draw(st.sampled_from(sorted(held)))
    more = dict(held) | {module: held[module] | {newcomer}}
    assert tf(more, TEAM) >= tf(held, TEAM)


def attempt(module, who, exercise, passed, days):
    return Attempt(module, who, exercise, passed, NOW - timedelta(days=days), 30)


def test_proven_people_count_each_person_once_by_their_latest_drill_in_90_days():
    attempts = [
        attempt("a.py", "ann", "e1", False, 80),
        attempt("a.py", "ann", "e1", True, 79),  # her latest exercise: passed on a retry
        attempt("b.py", "bo", "e1", True, 60),
        attempt("b.py", "bo", "e2", False, 10),  # his latest exercise failed
        attempt("a.py", "cy", "e3", True, 91),  # outside the window
        attempt("z.py", "dan", "e4", True, 5),  # another area
    ]
    assert proven_people(("a.py", "b.py"), attempts, NOW) == (2, 1)


@pytest.mark.parametrize(
    ("tried", "proven", "tf", "expected"),
    [
        (4, 0, 3, Continuity(Verdict.NOBODY, True, 4, 0, 3)),
        (3, 1, 0, Continuity(Verdict.ONE, True, 3, 1, 0)),
        (6, 5, 1, Continuity(Verdict.HOLDS, True, 6, 5, 1)),
        (2, 2, 0, Continuity(Verdict.NOBODY, False, 2, None, 0)),  # below 3, git speaks
        (0, 0, 1, Continuity(Verdict.ONE, False, 0, None, 1)),
        (1, 0, 2, Continuity(Verdict.HOLDS, False, 1, None, 2)),
    ],
)
def test_the_verdict_is_measured_from_3_people_and_estimated_below(tried, proven, tf, expected):
    assert continuity(tried, proven, tf, min_group=3) == expected


def test_measured_verdicts_are_surer_than_estimated_ones():
    ranks = [
        severity(continuity(tried, proven, key, 3))
        for tried, proven, key in [(4, 0, 0), (3, 1, 0), (0, 0, 0), (0, 0, 1), (0, 0, 2), (3, 2, 0)]
    ]
    assert ranks == [0, 1, 2, 3, 4, 5]


def test_the_share_measured_well_known_counts_lines():
    def assessed(path, lines, state, source):
        return Assessment(
            path, lines, state, source, Estimate(state, 0, 0, None, 0), None, False, 0, 0, 0.0, 0.0
        )

    assessments = {
        "a.py": assessed("a.py", 300, State.WELL_KNOWN, Source.MEASURED),
        "b.py": assessed(
            "b.py", 100, State.WELL_KNOWN, Source.ESTIMATED
        ),  # git alone proves nothing
        "c.py": assessed("c.py", 600, State.FRAGILE, Source.MEASURED),
    }
    assert measured_well_known_share([("a.py", "b.py"), ("c.py",)], assessments) == pytest.approx(
        0.3
    )
    assert measured_well_known_share([], assessments) is None
