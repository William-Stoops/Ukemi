"""What the area and file views say about each file (knowledge-model.md, 12.11).

From the same history and import graph as the rest of the report: the share agents wrote in a
year, the last change by a person and whether that person is on the team, who imports the file
and what it imports, and the lines changed each month by people and by agents.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final

from ukemi.domain.authorship import Author, agent_added, change_author
from ukemi.domain.knowledge import DAY, module_changes

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from ukemi.domain.authorship import AuthoredCommit

AI_WINDOW_DAYS: Final = 365
MONTHS: Final = 6


@dataclass(frozen=True, slots=True)
class MonthLines:
    """Lines added and removed in one calendar month (UTC), by people and by agents."""

    month: datetime  # its first day
    people: int
    agents: int


@dataclass(frozen=True, slots=True)
class Change:
    """One change to a file: when, whether a person made it, and the lines each side changed."""

    at: datetime
    human: bool  # as change_author decides: agents wrote at most half of its added lines
    people: int  # lines added and removed by people
    agents: int  # lines added and removed by agents


@dataclass(frozen=True, slots=True)
class ModuleFacts:
    """The facts of one file for its area's table and its own view."""

    ai_share: float | None
    last_human: datetime | None
    last_by_team: bool
    importers: tuple[str, ...]
    imports: tuple[str, ...]
    months: tuple[MonthLines, ...]  # the 6 months that end with the report's, oldest first
    changes_by_agents: int  # over the last 365 days, for the file view
    changes_by_team: int
    changes_by_former: int
    changes: tuple[Change, ...]  # every change, the newest first, for the file view's `since`


def module_facts(
    commits: Sequence[AuthoredCommit],
    graph: Mapping[str, frozenset[str]],
    team: frozenset[str],
    person: Callable[[str, str], str],
    known_agents: tuple[str, ...],
    now: datetime,
) -> dict[str, ModuleFacts]:
    """The facts of every module of the graph."""
    modules = sorted(graph)
    starts = _month_starts(now)
    since = now - AI_WINDOW_DAYS * DAY
    tallies = {m: _Tally(starts) for m in modules}
    for module, commit, change in module_changes(commits, modules):
        if commit.authored_at > now:
            continue
        by_agent = agent_added(commit, change, known_agents)
        author = change_author(commit, change, known_agents)
        tallies[module].add(
            commit, change.added, change.deleted, by_agent, author, since, person, team
        )
    importers: dict[str, list[str]] = {m: [] for m in modules}
    for module, imported in graph.items():
        for target in imported:
            if target in importers and target != module:
                importers[target].append(module)
    return {
        m: tallies[m].facts(tuple(sorted(importers[m])), tuple(sorted(graph[m] - {m})))
        for m in modules
    }


def _month_starts(now: datetime) -> tuple[datetime, ...]:
    year, month = now.year, now.month
    starts = []
    for _ in range(MONTHS):
        starts.append(datetime(year, month, 1, tzinfo=UTC))
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return tuple(reversed(starts))


class _Tally:
    """One module's changes, newest first, as module_changes gives them."""

    def __init__(self, starts: tuple[datetime, ...]) -> None:
        self.starts = starts
        self.people = [0] * len(starts)
        self.agents = [0] * len(starts)
        self.added = self.agent_lines = 0
        self.last_human: datetime | None = None
        self.last_by_team = False
        self.by_agents = self.by_team = self.by_former = 0
        self.changes: list[Change] = []

    def add(
        self,
        commit: AuthoredCommit,
        added: int,
        deleted: int,
        by_agent: int,
        author: Author,
        since: datetime,
        person: Callable[[str, str], str],
        team: frozenset[str],
    ) -> None:
        when = commit.authored_at.astimezone(UTC)
        human = author is Author.HUMAN
        on_team = person(commit.author_name, commit.author_email) in team
        if human and self.last_human is None:  # the newest human change comes first
            self.last_human, self.last_by_team = commit.authored_at, on_team
        if when >= since:
            self.added += added
            self.agent_lines += by_agent
            if not human:
                self.by_agents += 1
            elif on_team:
                self.by_team += 1
            else:
                self.by_former += 1
        change = Change(
            commit.authored_at,
            human,
            people=added - by_agent + (deleted if human else 0),
            agents=by_agent + (0 if human else deleted),
        )
        self.changes.append(change)
        index = self._month(when)
        if index is not None:
            self.people[index] += change.people
            self.agents[index] += change.agents

    def _month(self, when: datetime) -> int | None:
        for index in range(len(self.starts) - 1, -1, -1):
            if when >= self.starts[index]:
                return index
        return None

    def facts(self, importers: tuple[str, ...], imports: tuple[str, ...]) -> ModuleFacts:
        return ModuleFacts(
            ai_share=self.agent_lines / self.added if self.added else None,
            last_human=self.last_human,
            last_by_team=self.last_by_team,
            importers=importers,
            imports=imports,
            months=tuple(
                MonthLines(s, p, a)
                for s, p, a in zip(self.starts, self.people, self.agents, strict=True)
            ),
            changes_by_agents=self.by_agents,
            changes_by_team=self.by_team,
            changes_by_former=self.by_former,
            changes=tuple(self.changes),
        )
