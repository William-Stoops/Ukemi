"""The estimate from git: who on the current team knows each module (knowledge-model.md, 3).

Only human changes are anyone's knowledge (``authorship.change_author``). For each person and
module, the degree of authorship of Avelino et al. (ICPC 2016, after Fritz et al., TOSEM 2014)
says whether they are an author; a retention that halves every 45 days, more slowly with
repeated changes, says whether they still remember. Per-person values stay in these results,
which the report reduces to counts.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from ukemi.domain.authorship import Author, AuthoredCommit, ChangeKind, FileChange, change_author

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence

    from ukemi.domain.team import Member

DAY: Final = timedelta(days=1)
WELL_KNOWN_KNOWERS: Final = 2  # the smallest team that survives one person leaving
_CREATIONS: Final = frozenset({ChangeKind.ADDED, ChangeKind.COPIED})


class State(StrEnum):
    """How well the team knows a module: four ordinal states (knowledge-model.md, 5)."""

    WELL_KNOWN = "well known"
    FRAGILE = "fragile"
    BARELY_KNOWN = "barely known"
    NOBODY_KNOWS = "nobody knows"


@dataclass(frozen=True, slots=True)
class ModelParams:
    """The parameters of knowledge-model.md, section 10."""

    half_life_days: float = 45.0
    author_share: float = 0.75
    author_minimum: float = 3.293
    knows: float = 0.5
    churn_days: int = 90
    team_days: int = 365
    min_group: int = 3
    well_known_rate: float = 0.75
    fragile_rate: float = 0.5


@dataclass(frozen=True, slots=True)
class Contribution:
    """One person's human changes to one module."""

    created: bool
    changes: int
    days: int  # distinct days (UTC) with a change
    last: datetime


@dataclass(frozen=True, slots=True)
class ModuleHistory:
    """What git says about one module, its renames followed."""

    path: str
    change_dates: tuple[datetime, ...]  # every change, human or agent
    people: Mapping[str, Contribution]


@dataclass(frozen=True, slots=True)
class Estimate:
    """The estimated state of a module, with the counts the report may show."""

    state: State
    knowers: int  # the bus factor: the module's authors who are on the team
    remembering: int  # those of them whose retention is at least ``knows``
    last_author_change: datetime | None  # the latest human change by one of those authors
    authors: int  # the module's authors, on the team or not


@dataclass(slots=True)
class _Tally:
    """A contribution while the history is read, from its first change; frozen once complete."""

    last: datetime
    created: bool = False
    changes: int = 0
    days: set[date] = field(default_factory=set)

    def add(self, when: datetime, change: FileChange) -> None:
        self.changes += 1
        self.days.add(when.astimezone(UTC).date())
        self.created |= change.kind in _CREATIONS
        self.last = max(self.last, when)

    def frozen(self) -> Contribution:
        return Contribution(self.created, self.changes, len(self.days), self.last)


def person_key(members: Sequence[Member]) -> Callable[[str, str], str]:
    """How to tell people apart: by team-file line when one matches, else by e-mail."""

    def key(name: str, email: str) -> str:
        for index, member in enumerate(members):
            if member.matches(name, email):
                return f"team:{index}"
        return email.lower()

    return key


def module_changes(
    commits: Sequence[AuthoredCommit], modules: Collection[str]
) -> Iterator[tuple[str, AuthoredCommit, FileChange]]:
    """Each change to each module, from the newest, following renames back in time.

    A rename carries a module's history to its older path; a creation ends it, so that an older
    file once at the same path is not taken for this one.
    """
    alias = {path: path for path in modules}
    for commit in reversed(commits):
        for change in commit.files:
            module = alias.get(change.path)
            if module is None:
                continue
            yield module, commit, change
            if change.kind in _CREATIONS or change.kind is ChangeKind.RENAMED:
                del alias[change.path]  # before this commit, the path was another file or none
            if change.kind is ChangeKind.RENAMED and change.previous_path is not None:
                alias[change.previous_path] = module


def module_histories(
    commits: Sequence[AuthoredCommit],
    modules: Collection[str],
    known_agents: tuple[str, ...],
    person: Callable[[str, str], str],
) -> dict[str, ModuleHistory]:
    """Gather the changes of each module, its renames followed (``module_changes``)."""
    dates: dict[str, list[datetime]] = {path: [] for path in modules}
    tallies: dict[str, dict[str, _Tally]] = {path: {} for path in modules}
    for module, commit, change in module_changes(commits, modules):
        dates[module].append(commit.authored_at)
        if change_author(commit, change, known_agents) is Author.HUMAN:
            who = person(commit.author_name, commit.author_email)
            tally = tallies[module].setdefault(who, _Tally(commit.authored_at))
            tally.add(commit.authored_at, change)
    return {
        path: ModuleHistory(
            path,
            tuple(sorted(dates[path])),
            {who: tally.frozen() for who, tally in tallies[path].items()},
        )
        for path in modules
    }


def degree_of_authorship(contribution: Contribution, all_changes: int) -> float:
    """``3.293 + 1.098·FA + 0.164·DL - 0.321·ln(1 + AC)`` (knowledge-model.md, 3.1).

    ``AC`` is every change by someone else, plus every agent change, including the person's
    own: all changes of the module but the person's human ones.
    """
    first = 1.0 if contribution.created else 0.0
    others = all_changes - contribution.changes
    return 3.293 + 1.098 * first + 0.164 * contribution.changes - 0.321 * math.log1p(others)


def authors(history: ModuleHistory, params: ModelParams) -> frozenset[str]:
    """The people whose degree of authorship makes them authors of the module."""
    degrees = {
        who: degree_of_authorship(contribution, len(history.change_dates))
        for who, contribution in history.people.items()
    }
    if not degrees:
        return frozenset()
    best = max(degrees.values())
    return frozenset(
        who
        for who, degree in degrees.items()
        if degree >= params.author_minimum and degree / best > params.author_share
    )


def retention(contribution: Contribution, now: datetime, params: ModelParams) -> float:
    """``2 ^ (-days / h)`` with ``h = H · (1 + ln n)`` (knowledge-model.md, 3.2)."""
    days = max(0.0, (now - contribution.last) / DAY)
    half_life = params.half_life_days * (1 + math.log(contribution.days))
    return float(2.0 ** (-days / half_life))


def recent_people(
    commits: Iterable[AuthoredCommit],
    now: datetime,
    params: ModelParams,
    known_agents: tuple[str, ...],
    person: Callable[[str, str], str],
) -> frozenset[str]:
    """The default team: people with a human change in the ``team_days`` before ``now``."""
    since = now - params.team_days * DAY
    return frozenset(
        person(commit.author_name, commit.author_email)
        for commit in commits
        if since <= commit.authored_at <= now
        and any(change_author(commit, c, known_agents) is Author.HUMAN for c in commit.files)
    )


def estimate(
    history: ModuleHistory, team: Collection[str], now: datetime, params: ModelParams
) -> Estimate:
    """The estimated state of a module (knowledge-model.md, 3.3).

    The team's authors set the state; forgetting lowers it by one step at most, and never
    while a single author remains: git cannot tell that an author has forgotten everything,
    only a drill can measure that nobody knows.
    """
    written_by = authors(history, params)
    team_authors = written_by.intersection(team)
    remembering = sum(
        1 for who in team_authors if retention(history.people[who], now, params) >= params.knows
    )
    if len(team_authors) >= WELL_KNOWN_KNOWERS:
        state = State.WELL_KNOWN if remembering >= WELL_KNOWN_KNOWERS else State.FRAGILE
    elif team_authors:
        state = State.FRAGILE
    elif any(who in team for who in history.people):
        state = State.BARELY_KNOWN  # changed by the team, but written by none of it
    else:
        state = State.NOBODY_KNOWS
    last = max((history.people[who].last for who in team_authors), default=None)
    return Estimate(state, len(team_authors), remembering, last, len(written_by))


def churn(history: ModuleHistory, now: datetime, params: ModelParams) -> int:
    """Changes to the module, human or agent, in the ``churn_days`` before ``now``."""
    since = now - params.churn_days * DAY
    return sum(1 for when in history.change_dates if since <= when <= now)
