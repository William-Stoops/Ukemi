"""What makes an area one that must not fail (knowledge-model.md, 12.6 to 12.9).

Fixes and reverts come from commit subjects; entry points from each module's syntax tree,
which is read, never run. Both are pure: the application passes the texts and the history.
"""

from __future__ import annotations

import ast
import re
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from ukemi.domain.knowledge import DAY, module_changes

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from ukemi.domain.authorship import AuthoredCommit

FIX_WINDOW_DAYS: Final = 90
_FIX: Final = re.compile(r"^(fix|hotfix|bugfix|revert)\b")
_HTTP_VERBS: Final = frozenset(
    {"get", "post", "put", "patch", "delete", "route", "api_route", "websocket"}
)
_WORKERS: Final = frozenset({"task", "shared_task"})
_COMMANDS: Final = frozenset({"command", "group"})


class EntryKind(StrEnum):
    """How code is reached from outside the repository."""

    HTTP = "http"
    WORKER = "worker"
    CLI = "cli"


def is_fix(subject: str) -> bool:
    """Whether a commit subject is a fix or a revert (12.6)."""
    lowered = subject.lower()
    return bool(_FIX.match(lowered)) or "hotfix" in lowered


def fixes(modules: Sequence[str], commits: Sequence[AuthoredCommit], now: datetime) -> int:
    """The commits of the 90 days before ``now`` that touch the modules and are fixes."""
    since = now - FIX_WINDOW_DAYS * DAY
    return len(
        {
            commit.sha
            for _, commit, _ in module_changes(commits, modules)
            if since <= commit.authored_at <= now and is_fix(commit.subject)
        }
    )


def entry_points(path: str, source: str, *, is_script: bool = False) -> frozenset[EntryKind]:
    """The kinds of entry point a module holds (12.7); none when it does not parse.

    Args:
        path: The module's path, for `urls.py`.
        source: Its text.
        is_script: Whether `[project.scripts]` of the root `pyproject.toml` names it.
    """
    kinds: set[EntryKind] = {EntryKind.CLI} if is_script else set()
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return frozenset(kinds)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            kinds.update(
                kind for decorator in node.decorator_list if (kind := _decorated(decorator))
            )
    if any(_is_main_block(node) for node in tree.body):
        kinds.add(EntryKind.CLI)
    if path.rsplit("/", 1)[-1] == "urls.py" and _defines(tree, "urlpatterns"):
        kinds.add(EntryKind.HTTP)
    return frozenset(kinds)


def _decorated(decorator: ast.expr) -> EntryKind | None:
    called = decorator.func if isinstance(decorator, ast.Call) else decorator
    name = _last_name(called)
    if (
        isinstance(decorator, ast.Call)
        and isinstance(called, ast.Attribute)
        and name in _HTTP_VERBS
    ):
        return EntryKind.HTTP
    if name == "api_view":
        return EntryKind.HTTP
    if name in _WORKERS:
        return EntryKind.WORKER
    if name in _COMMANDS:
        return EntryKind.CLI
    return None


def _last_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return None


def _is_main_block(node: ast.stmt) -> bool:
    """`if __name__ == "__main__":` at the module's top level."""
    if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
        return False
    test = node.test
    sides = [test.left, *test.comparators]
    return (
        len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and any(isinstance(side, ast.Name) and side.id == "__name__" for side in sides)
        and any(isinstance(side, ast.Constant) and side.value == "__main__" for side in sides)
    )


def _defines(tree: ast.Module, name: str) -> bool:
    for node in tree.body:
        targets = (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.target]
            if isinstance(node, ast.AnnAssign | ast.AugAssign)
            else []
        )
        if any(isinstance(target, ast.Name) and target.id == name for target in targets):
            return True
    return False


def script_modules(targets: Sequence[str]) -> frozenset[str]:
    """The modules `[project.scripts]` names: `pkg.cli:main` gives `pkg.cli`."""
    return frozenset(
        module.strip()
        for target in targets
        if (module := target.partition(":")[0].strip()) and module.replace(".", "_").isidentifier()
    )
