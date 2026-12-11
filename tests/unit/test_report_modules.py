"""What the area and file views say about each file (knowledge-model.md, 12.11)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ukemi.application.report_modules import module_facts
from ukemi.domain.authorship import AuthoredCommit, ChangeKind, FileChange

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
AGENTS = ("Claude",)
CLAUDE = "Claude <noreply@anthropic.com>"


def commit(
    when, who, added, deleted=0, *, path="m.py", trailer=None, notes=None, kind=ChangeKind.MODIFIED
):
    change = FileChange(path, kind, added, deleted)
    co = (trailer,) if trailer else ()
    return AuthoredCommit(f"{when:%Y%m%d}{who}", when, who, f"{who}@x.io", co, (change,), notes)


COMMITS = (
    commit(datetime(2025, 9, 1, tzinfo=UTC), "dan", 100, kind=ChangeKind.ADDED),  # left since
    commit(datetime(2026, 7, 14, tzinfo=UTC), "dan", 10, 2),
    commit(datetime(2026, 9, 3, tzinfo=UTC), "bob", 40, 5, trailer=CLAUDE),
    commit(
        datetime(2026, 11, 20, tzinfo=UTC), "ann", 8, 4, notes={"m.py": 6}
    ),  # 6 of 8 by an agent
    commit(datetime(2026, 12, 2, tzinfo=UTC), "ann", 3, 1),
)
GRAPH = {"m.py": frozenset({"util.py"}), "util.py": frozenset(), "api.py": frozenset({"m.py"})}


def facts():
    return module_facts(
        COMMITS, GRAPH, frozenset({"ann@x.io", "bob@x.io"}), lambda _n, e: e, AGENTS, NOW
    )["m.py"]


def test_a_file_knows_its_last_human_change_and_whether_its_author_stayed():
    found = facts()
    assert (found.last_human, found.last_by_team) == (datetime(2026, 12, 2, tzinfo=UTC), True)
    assert (found.importers, found.imports) == (("api.py",), ("util.py",))


def test_the_share_written_by_agents_counts_the_lines_of_a_year():
    # Within 365 days: dan 10, bob's agent 40, ann 8 with 6 attested, ann 3.
    assert facts().ai_share == pytest.approx((40 + 6) / (10 + 40 + 8 + 3))


def test_changes_are_counted_by_agents_people_on_the_team_and_people_who_left():
    found = facts()
    # Agents wrote 6 of the 8 lines of ann's November change: it counts as an agent's.
    assert (found.changes_by_agents, found.changes_by_team, found.changes_by_former) == (2, 1, 1)


def test_lines_changed_each_month_split_people_and_agents_over_six_months():
    months = facts().months
    assert [m.month.month for m in months] == [7, 8, 9, 10, 11, 12]
    assert [(m.people, m.agents) for m in months] == [
        (12, 0), (0, 0), (0, 45), (0, 0), (2, 10), (4, 0),
    ]  # fmt: skip


def test_each_change_keeps_its_date_its_maker_and_the_lines_of_each_newest_first():
    changes = facts().changes
    assert [(c.at.month, c.human, c.people, c.agents) for c in changes] == [
        (12, True, 4, 0), (11, False, 2, 10), (9, False, 0, 45), (7, True, 12, 0), (9, True, 100, 0),
    ]  # fmt: skip
