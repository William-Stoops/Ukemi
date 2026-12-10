"""The answer file a participant's script writes: what ``read_answer`` accepts and refuses."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime

import pytest

from ukemi.application.drill_answer import answer_name, read_answer, script_name
from ukemi.domain.errors import ConfigError

PATCH = "--- a/src/pkg/mod.py\n+++ b/src/pkg/mod.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
META = {
    "version": 1,
    "exercise_id": "2026-W51-a1b2",
    "login": "carol",
    "opened_at": "2026-12-10T20:56:54+01:00",
    "submitted_at": "2026-12-10T20:40:00Z",
}


def answer_zip(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_names_follow_the_login():
    assert (script_name("carol"), answer_name("carol")) == ("carol-rendu.sh", "carol-reponse.zip")


def test_a_well_formed_answer_is_read_as_it_is():
    answer = read_answer(answer_zip({"answer.json": json.dumps(META), "fix.patch": PATCH}))
    assert (answer.exercise_id, answer.login, answer.patch) == ("2026-W51-a1b2", "carol", PATCH)
    assert answer.opened_at == datetime(2026, 12, 10, 19, 56, 54, tzinfo=UTC)
    assert answer.submitted_at == datetime(2026, 12, 10, 20, 40, tzinfo=UTC)


@pytest.mark.parametrize(
    ("members", "message"),
    [
        ({"fix.patch": PATCH}, "holds answer.json and fix.patch only"),
        (
            {"answer.json": json.dumps(META), "fix.patch": PATCH, "notes.txt": "hi"},
            "holds answer.json and fix.patch only",
        ),
        ({"answer.json": json.dumps(META), "../fix.patch": PATCH}, "only"),
        ({"answer.json": json.dumps(META | {"login": "-carol"}), "fix.patch": PATCH}, "invalid"),
        ({"answer.json": json.dumps(META | {"extra": 1}), "fix.patch": PATCH}, "invalid"),
        (
            {
                "answer.json": json.dumps(META | {"opened_at": "2026-12-10T20:56:54"}),
                "fix.patch": PATCH,
            },
            "invalid",
        ),
        ({"answer.json": json.dumps(META), "fix.patch": b"\xff\xfe"}, "UTF-8"),
        ({"answer.json": json.dumps(META), "fix.patch": "x" * (5 * 1024 * 1024 + 1)}, "too large"),
    ],
)
def test_anything_else_is_refused(members, message):
    with pytest.raises(ConfigError, match=message):
        read_answer(answer_zip(members))


def test_a_file_that_is_not_a_zip_is_refused():
    with pytest.raises(ConfigError, match="not a zip"):
        read_answer(b"diff --git a/x b/x\n")
