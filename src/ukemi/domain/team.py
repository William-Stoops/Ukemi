"""The current team, from the team file of ``ukemi report --team`` (knowledge-model.md, 1.1).

One person per line: the e-mails and names they commit under, separated by commas. Blank lines
and lines starting with ``#`` are ignored. The file holds personal data: it is read to match git
identities, and nothing from it ever reaches the report.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ukemi.domain.errors import ConfigError

_COMMENT: Final = "#"
_SEPARATOR: Final = ","


@dataclass(frozen=True, slots=True)
class Member:
    """One person of the team: e-mails (lower-cased) and exact names they commit under."""

    emails: frozenset[str]
    names: frozenset[str]

    def matches(self, name: str, email: str) -> bool:
        """Tell whether a git identity, after ``.mailmap``, is this person."""
        return email.lower() in self.emails or name in self.names


def parse_team(text: str) -> tuple[Member, ...]:
    """Read a team file.

    Raises:
        ConfigError: An e-mail or a name appears on two lines, or the file lists nobody.
    """
    members: list[Member] = []
    first_line: dict[str, int] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith(_COMMENT):
            continue
        identities = [part.strip() for part in line.split(_SEPARATOR) if part.strip()]
        emails = frozenset(part.lower() for part in identities if "@" in part)
        names = frozenset(part for part in identities if "@" not in part)
        for identity in emails | names:
            if identity in first_line:  # the message names lines, never a person
                raise ConfigError(
                    f"team file, line {number}: an e-mail or a name is already on line "
                    f"{first_line[identity]}"
                )
            first_line[identity] = number
        members.append(Member(emails, names))
    if not members:
        raise ConfigError("the team file lists nobody")
    return tuple(members)
