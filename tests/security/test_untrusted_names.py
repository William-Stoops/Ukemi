"""AT-08 locally: untrusted names never reach a shell and are validated before use."""

from __future__ import annotations

import pytest

from ukemi.application.start import answer_branch
from ukemi.domain.errors import ForgeError


@pytest.mark.parametrize(
    "login",
    ["$(id)", "a;rm -rf /", "ada\nrun", "-ada", "ada-", "a" * 40, "a/../b", "`id`", ""],
)
def test_malicious_logins_are_refused(login):
    with pytest.raises(ForgeError):
        answer_branch("2026-W51-a1b2", login)


def test_valid_logins_are_accepted():
    assert answer_branch("2026-W51-a1b2", "Ada-Lovelace42") == "answer/2026-W51-a1b2/Ada-Lovelace42"
