"""The estimate from git (knowledge-model.md, section 3), with the values the model quotes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ukemi.domain.authorship import AuthoredCommit, ChangeKind, FileChange
from ukemi.domain.knowledge import (
    Contribution,
    ModelParams,
    State,
    authors,
    churn,
    degree_of_authorship,
    estimate,
    module_histories,
    person_key,
    recent_people,
    retention,
)
from ukemi.domain.team import parse_team

AGENTS = ("Claude", "Copilot", "Cursor", "Codex", "Devin")
PARAMS = ModelParams()
NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
CLAUDE = "Claude <noreply@anthropic.com>"
by_email = person_key(())


def day(days_ago):
    return NOW - timedelta(days=days_ago)


def commit(days_ago, who, *changes, trailer=None):
    files = tuple(FileChange(path, kind, added, 0, before) for path, kind, added, before in changes)
    co = (trailer,) if trailer else ()
    return AuthoredCommit(f"{days_ago}{who}", day(days_ago), who, f"{who}@x.io", co, files)


def edit(path, added=3):
    return (path, ChangeKind.MODIFIED, added, None)


def create(path, added=10):
    return (path, ChangeKind.ADDED, added, None)


@pytest.mark.parametrize(
    ("created", "changes", "all_changes", "expected"),
    [(True, 1, 1, 4.555), (False, 1, 2, 3.234), (False, 3, 6, 3.340)],
)
def test_the_degree_of_authorship_gives_the_values_of_the_model(
    created, changes, all_changes, expected
):
    contribution = Contribution(created, changes, changes, NOW)
    assert degree_of_authorship(contribution, all_changes) == pytest.approx(expected, abs=5e-4)


@pytest.mark.parametrize(
    ("days", "changes_on_days", "kept"),
    [(30, 1, 0.63), (90, 1, 0.25), (180, 1, 0.06), (90, 2, 0.44), (90, 5, 0.59), (180, 10, 0.43)],
)
def test_retention_gives_the_values_of_the_model(days, changes_on_days, kept):
    contribution = Contribution(False, changes_on_days, changes_on_days, day(days))
    assert retention(contribution, NOW, PARAMS) == pytest.approx(kept, abs=5e-3)


@given(st.floats(0, 3000), st.floats(0, 3000), st.integers(1, 50), st.integers(1, 50))
def test_retention_fades_with_time_and_holds_better_with_repetition(t1, t2, n1, n2):
    early, late = sorted((t1, t2))
    few, many = sorted((n1, n2))
    kept = lambda days, n: retention(Contribution(False, n, n, day(days)), NOW, PARAMS)  # noqa: E731
    assert kept(late, few) <= kept(early, few)
    assert kept(early, few) <= kept(early, many)


def test_renames_carry_history_and_a_creation_ends_it():
    commits = [
        commit(900, "old", create("src/core.py")),  # another file once at the same path
        commit(800, "old", ("src/core.py", ChangeKind.DELETED, 0, None)),
        commit(300, "alice", create("src/a.py")),
        commit(200, "bob", edit("src/a.py")),
        commit(100, "alice", ("src/core.py", ChangeKind.RENAMED, 1, "src/a.py")),
    ]
    history = module_histories(commits, ["src/core.py"], AGENTS, by_email)["src/core.py"]
    assert sorted(history.people) == ["alice@x.io", "bob@x.io"]
    assert history.people["alice@x.io"].created
    assert len(history.change_dates) == 3


def test_agent_changes_are_nobody_s_and_count_against_everyone():
    commits = [
        commit(300, "alice", create("m.py"), trailer=CLAUDE),  # created by an agent
        commit(200, "alice", edit("m.py")),
        commit(100, "alice", edit("m.py"), trailer=CLAUDE),
    ]
    history = module_histories(commits, ["m.py"], AGENTS, by_email)["m.py"]
    alice = history.people["alice@x.io"]
    assert (alice.created, alice.changes) == (False, 1)  # FA = 0, DL = 1
    assert degree_of_authorship(alice, len(history.change_dates)) == pytest.approx(
        3.293 + 0.164 - 0.321 * 1.0986, abs=1e-3
    )  # AC = 2, both agent changes, one of them her own commit


def test_the_estimate_comes_from_the_team_s_authors():
    # 8 changes: carol created it (DOA 3.888), bob made 6 on 6 days (3.924), alice 1 (2.790).
    commits = [commit(400, "carol", create("m.py")), commit(20, "alice", edit("m.py"))]
    commits += [commit(days, "bob", edit("m.py")) for days in range(15, 9, -1)]
    history = module_histories(commits, ["m.py"], AGENTS, by_email)["m.py"]
    assert authors(history, PARAMS) == {"bob@x.io", "carol@x.io"}
    both = estimate(history, {"bob@x.io", "carol@x.io"}, NOW, PARAMS)
    assert (both.state, both.knowers, both.remembering) == (State.FRAGILE, 2, 1)  # carol forgot
    one = estimate(history, {"alice@x.io", "bob@x.io"}, NOW, PARAMS)
    assert (one.state, one.knowers, one.last_author_change) == (State.FRAGILE, 1, day(10))
    changed = estimate(history, {"alice@x.io"}, NOW, PARAMS)  # on the team, not an author
    assert (changed.state, changed.knowers, changed.last_author_change) == (
        State.BARELY_KNOWN,
        0,
        None,
    )
    stranger = estimate(history, {"dan@x.io"}, NOW, PARAMS)
    assert (stranger.state, stranger.knowers) == (State.NOBODY_KNOWS, 0)
    # The file view counts every author, on the team or not.
    assert {both.authors, one.authors, stranger.authors} == {2}


def test_an_author_on_the_team_keeps_a_module_fragile_however_long_ago():
    # Only a drill can measure that nobody knows: git cannot tell that an author forgot it all.
    commits = [commit(730, "alice", create("m.py")), commit(729, "alice", edit("m.py"))]
    history = module_histories(commits, ["m.py"], AGENTS, by_email)["m.py"]
    alone = estimate(history, {"alice@x.io"}, NOW, PARAMS)
    assert (alone.state, alone.knowers, alone.remembering) == (State.FRAGILE, 1, 0)


def test_forgetting_lowers_a_well_known_module_by_one_step_at_most():
    commits = [commit(800, "alice", create("m.py")), commit(790, "alice", edit("m.py"))]
    commits += [commit(days, "bob", edit("m.py")) for days in (780, 770, 760)]
    history = module_histories(commits, ["m.py"], AGENTS, by_email)["m.py"]
    team = {"alice@x.io", "bob@x.io"}
    assert estimate(history, team, day(750), PARAMS).state is State.WELL_KNOWN  # 40 and 10 days
    forgotten = estimate(history, team, NOW, PARAMS)
    assert (forgotten.state, forgotten.knowers, forgotten.remembering) == (State.FRAGILE, 2, 0)


@given(st.lists(st.tuples(st.integers(0, 400), st.sampled_from("abcd")), min_size=1, max_size=30))
def test_the_bus_factor_counts_the_team_s_authors_and_never_hides_one(changes):
    commits = [commit(400, "a", create("m.py"))] + [commit(d, w, edit("m.py")) for d, w in changes]
    commits.sort(key=lambda c: c.authored_at)
    history = module_histories(commits, ["m.py"], AGENTS, by_email)["m.py"]
    team = {"a@x.io", "b@x.io"}
    estimated = estimate(history, team, NOW, PARAMS)
    assert estimated.knowers == len(authors(history, PARAMS) & team)
    assert estimated.remembering <= estimated.knowers
    if estimated.knowers:
        assert estimated.state in {State.WELL_KNOWN, State.FRAGILE}


def test_the_default_team_is_who_changed_code_in_the_last_year_by_hand():
    commits = [
        commit(400, "carol", edit("m.py")),
        commit(100, "alice", edit("m.py")),
        commit(50, "dependabot[bot]", edit("m.py")),
        commit(10, "bob", edit("m.py"), trailer=CLAUDE),
    ]
    assert recent_people(commits, NOW, PARAMS, AGENTS, by_email) == {"alice@x.io"}


def test_a_team_line_makes_one_person_of_several_e_mails():
    key = person_key(parse_team("alice@x.io, alice@home.example\nbob@x.io"))
    assert key("Alice", "ALICE@home.example") == key("A", "alice@x.io") == "team:0"
    assert key("Bob", "bob@x.io") == "team:1"
    assert key("Eve", "eve@x.io") == "eve@x.io"


def test_churn_counts_every_change_of_the_last_90_days():
    commits = [commit(200, "a", create("m.py")), commit(80, "a", edit("m.py"))]
    commits += [commit(5, "b", edit("m.py"), trailer=CLAUDE)]
    history = module_histories(commits, ["m.py"], AGENTS, by_email)["m.py"]
    assert churn(history, NOW, PARAMS) == 2
