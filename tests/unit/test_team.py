"""The team file of ``ukemi report --team`` (knowledge-model.md, 1.1)."""

from __future__ import annotations

import pytest

from ukemi.domain.errors import ConfigError
from ukemi.domain.team import parse_team

TEAM = """
# current team
Alice@Example.com, Alice Martin, 12345+alice@users.noreply.github.com

bob@example.com
"""


def test_each_line_is_a_person_with_the_identities_they_commit_under():
    alice, bob = parse_team(TEAM)
    assert alice.matches("A. Martin", "ALICE@example.com")  # e-mails ignore case
    assert alice.matches("Alice Martin", "other@example.com")  # names are exact
    assert not alice.matches("alice martin", "other@example.com")
    assert bob.matches("Robert", "bob@example.com")
    assert not bob.matches("Alice Martin", "alice@example.com")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "alice@example.com\nALICE@example.com, Al",
            "line 2: an e-mail or a name is already on line 1",
        ),
        ("# nobody\n\n", "lists nobody"),
    ],
)
def test_a_person_twice_or_nobody_is_refused(text, message):
    with pytest.raises(ConfigError, match=message) as raised:
        parse_team(text)
    assert "alice" not in str(raised.value).lower()  # an error never repeats personal data
