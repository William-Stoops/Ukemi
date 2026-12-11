"""Fixes and reverts, and entry points (knowledge-model.md, 12.6 and 12.7)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from ukemi.domain.authorship import AuthoredCommit, ChangeKind, FileChange
from ukemi.domain.signals import EntryKind, entry_points, fixes, is_fix, script_modules

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("subject", "fix"),
    [
        ("fix: round half up", True),
        ("fix(api): keep the venue on reconnect", True),
        ("Fix rounding", True),
        ('Revert "Add the venue cache"', True),
        ("hotfix: stale prices", True),
        ("bugfix limits", True),
        ("Emergency hotfix for the FIX gateway", True),
        ("feat: fixed income desk", False),  # "fix" is not the first word
        ("fixture for the ledger", False),
        ("refactor: prefix the keys", False),
        ("", False),
    ],
)
def test_a_fix_is_read_from_the_subject(subject, fix):
    assert is_fix(subject) is fix


def commit(days, path, subject, kind=ChangeKind.MODIFIED, previous=None):
    change = FileChange(path, kind, 1, 1, previous)
    return AuthoredCommit(
        f"c{days}", NOW - timedelta(days=days), "a", "a@x.io", (), (change,), None, subject
    )


def test_fixes_count_commits_of_90_days_on_the_modules_their_renames_followed():
    commits = (
        commit(120, "pkg/old.py", "fix: too old"),
        commit(80, "pkg/old.py", "fix: before the rename"),
        commit(60, "pkg/new.py", "move it", ChangeKind.RENAMED, "pkg/old.py"),
        commit(30, "pkg/new.py", 'Revert "move"'),
        commit(20, "pkg/other.py", "fix: elsewhere"),
        commit(10, "pkg/new.py", "docs: a comment"),
    )
    assert fixes(("pkg/new.py",), commits, NOW) == 2


ROUTES = """
from fastapi import APIRouter
router = APIRouter()

@router.post("/orders")
async def place(order):
    return order
"""
FLASK = '@bp.route("/")\ndef index():\n    return ""\n'
DRF = "@api_view(['GET'])\ndef ping(request):\n    return None\n"
CELERY = "@app.task\ndef settle():\n    pass\n\n@shared_task\ndef close():\n    pass\n"
CELERY_CALL = "@celery.task(bind=True)\ndef settle(self):\n    pass\n"
CLICK = "import click\n\n@click.command()\ndef main():\n    pass\n"
TYPER = "@app.command()\ndef run():\n    pass\n"
MAIN = 'def main():\n    pass\n\nif __name__ == "__main__":\n    main()\n'
URLS = "from django.urls import path\nurlpatterns = [path('', view)]\n"
PLAIN = "def get(cache, key):\n    return cache.get(key)\n\n@property\ndef x(self):\n    return 1\n"


@pytest.mark.parametrize(
    ("path", "source", "kinds"),
    [
        ("api/orders.py", ROUTES, {EntryKind.HTTP}),
        ("web/views.py", FLASK, {EntryKind.HTTP}),
        ("api/ping.py", DRF, {EntryKind.HTTP}),
        ("jobs/settle.py", CELERY, {EntryKind.WORKER}),
        ("jobs/bind.py", CELERY_CALL, {EntryKind.WORKER}),
        ("tool/cli.py", CLICK, {EntryKind.CLI}),
        ("tool/app.py", TYPER, {EntryKind.CLI}),
        ("tool/run.py", MAIN, {EntryKind.CLI}),
        ("site/urls.py", URLS, {EntryKind.HTTP}),
        ("site/routes.py", URLS, set()),  # urlpatterns counts only in urls.py
        ("lib/cache.py", PLAIN, set()),
        ("lib/broken.py", "def (:\n", set()),
        ("api/both.py", ROUTES + MAIN, {EntryKind.HTTP, EntryKind.CLI}),
    ],
)
def test_entry_points_are_read_from_the_syntax_tree(path, source, kinds):
    assert entry_points(path, source) == kinds


def test_a_project_script_is_a_command_line_entry_point():
    assert script_modules(["desk.cli:main", " desk.admin : run", "bad target:x", ""]) == {
        "desk.cli",
        "desk.admin",
    }
    assert entry_points("desk/cli.py", "def main():\n    pass\n", is_script=True) == {EntryKind.CLI}
